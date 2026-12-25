"""Partitioning, encryption and mounts. The AI never reaches this module."""
import json
import os
import re
import subprocess
import tempfile
import time

from .hardware import LSBLK

EFI, ROOT = "FIGMENT_EFI", "FIGMENT_ROOT"
MAPPER = "figment"
SUBVOLUMES = {"@": "", "@home": "/home", "@log": "/var/log", "@pkg": "/var/cache/pacman/pkg",
              "@snapshots": "/.snapshots"}
OPTIONS = "noatime,compress=zstd"


class DiskError(RuntimeError):
    pass


def run(args, stdin=None):
    r = subprocess.run(args, input=stdin, capture_output=True, text=True)
    if r.returncode:
        raise DiskError(f"{args[0]} failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def partitions(disk):
    data = json.loads(run([*LSBLK, disk]))
    return [c for c in data["blockdevices"][0].get("children", []) if c["type"] == "part"]


def largest_free(disk):
    """Bytes in the biggest unallocated gap; 0 without a GPT partition table."""
    if "gpt" not in subprocess.run(["lsblk", "-dno", "PTTYPE", disk], capture_output=True, text=True).stdout:
        return 0
    first = int(run(["sgdisk", "-F", disk]).split()[-1])
    last = int(run(["sgdisk", "-E", disk]).split()[-1])
    sector = int(run(["blockdev", "--getss", disk]))
    return max(last - first, 0) * sector


def partition(disk, erase):
    before = set() if erase else {p["path"] for p in partitions(disk)}
    if erase:
        run(["wipefs", "--all", "--force", disk])
        run(["sgdisk", "--zap-all", disk])
    run(["sgdisk", "-n", "0:0:+1G", "-t", "0:ef00", "-c", f"0:{EFI}", disk])
    run(["sgdisk", "-n", "0:0:0", "-t", "0:8304", "-c", f"0:{ROOT}", disk])
    run(["partprobe", disk])
    run(["udevadm", "settle"])
    for _ in range(20):
        new = {p["partlabel"]: p["path"] for p in partitions(disk) if p["path"] not in before}
        if {EFI, ROOT} <= new.keys():
            return new[EFI], new[ROOT]
        time.sleep(0.5)
    raise DiskError("The new partitions did not appear.")


def prepare(disk, erase, passphrase=None, target="/mnt"):
    """Create the layout and mount it. Returns what the boot loader needs."""
    efi, root = partition(disk, erase)
    # Clears leftovers from whatever used to live in this space.
    run(["wipefs", "--all", efi])
    run(["wipefs", "--all", root])
    run(["mkfs.fat", "-F", "32", "-n", "FIGMENT", efi])
    device, luks = root, None
    if passphrase:
        run(["cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode", "--key-file", "-", root], passphrase)
        run(["cryptsetup", "open", "--key-file", "-", root, MAPPER], passphrase)
        luks = run(["cryptsetup", "luksUUID", root]).strip()
        device = f"/dev/mapper/{MAPPER}"
    run(["mkfs.btrfs", "--force", "--label", "figment", device])
    run(["mount", device, target])
    try:
        for name in SUBVOLUMES:
            run(["btrfs", "subvolume", "create", f"{target}/{name}"])
    finally:
        run(["umount", target])
    layout = {"efi": efi, "device": device, "luks": luks}
    mount(layout, target)
    return layout


def mount(layout, target="/mnt"):
    for name, path in SUBVOLUMES.items():
        run(["mount", "--mkdir", "-o", f"{OPTIONS},subvol={name}", layout["device"], target + path])
    run(["mount", "--mkdir", "-o", "umask=0077", layout["efi"], f"{target}/boot"])


def unmount(target="/mnt"):
    subprocess.run(["umount", "--recursive", target], capture_output=True)
    subprocess.run(["cryptsetup", "close", MAPPER], capture_output=True)


def unfinished():
    """Partitions left by an earlier Figment run: (efi, root, encrypted) or None."""
    data = json.loads(run(["lsblk", "-J", "-l", "-o", "PATH,PARTLABEL,FSTYPE"]))["blockdevices"]
    found = {}
    for p in data:
        found.setdefault(p.get("partlabel"), []).append(p)
    if len(found.get(EFI, [])) != 1 or len(found.get(ROOT, [])) != 1:
        return None
    root = found[ROOT][0]
    if root["fstype"] not in ("btrfs", "crypto_LUKS"):
        return None
    return found[EFI][0]["path"], root["path"], root["fstype"] == "crypto_LUKS"


def reopen(efi, root, passphrase=None, target="/mnt"):
    device, luks = root, None
    if passphrase:
        run(["cryptsetup", "open", "--key-file", "-", root, MAPPER], passphrase)
        luks, device = run(["cryptsetup", "luksUUID", root]).strip(), f"/dev/mapper/{MAPPER}"
    layout = {"efi": efi, "device": device, "luks": luks}
    mount(layout, target)
    return layout


# Volume numbers differ between computers and starts, so look for Windows on each.
WINDOWS_SCRIPT = """@echo -off
for %i in 0 1 2 3 4 5 6 7 8 9 A B C D E F
  if exist fs%i:\\EFI\\Microsoft\\Boot\\bootmgfw.efi then
    fs%i:\\EFI\\Microsoft\\Boot\\bootmgfw.efi
    exit
  endif
endfor
echo Windows was not found. Press any key to go back.
pause
exit
""".replace("\n", "\r\n")
ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"


def windows_loader(own_efi):
    """The boot partition Windows starts from, on any disk, or None. Only ever looks: read-only mounts."""
    data = json.loads(run(["lsblk", "-J", "-l", "-o", "PATH,PARTTYPE,FSTYPE"]))["blockdevices"]
    for p in data:
        if p.get("parttype") != ESP_TYPE or p["fstype"] != "vfat" or p["path"] == own_efi:
            continue
        with tempfile.TemporaryDirectory() as top:
            if subprocess.run(["mount", "-o", "ro", p["path"], top], capture_output=True).returncode:
                continue
            try:
                if os.path.exists(f"{top}/EFI/Microsoft/Boot/bootmgfw.efi"):
                    return p["path"]
            finally:
                run(["umount", top])
    return None


SAVED = {"@": "root", "@home": "home"}


def snapshot(name, target="/mnt"):
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise DiskError("bad restore point name")
    base = f"{target}/.snapshots/{name}"
    drop_snapshot(name, target)
    run(["mkdir", "-p", base])
    run(["btrfs", "subvolume", "snapshot", "-r", target or "/", f"{base}/root"])
    run(["btrfs", "subvolume", "snapshot", "-r", f"{target}/home", f"{base}/home"])


def has_snapshot(name, target="/mnt"):
    return all(os.path.isdir(f"{target}/.snapshots/{name}/{part}") for part in SAVED.values())


def delete_subvolume(path):
    """Including any inside it: systemd makes a few of its own."""
    if subprocess.run(["btrfs", "subvolume", "show", path], capture_output=True).returncode == 0:
        run(["btrfs", "subvolume", "delete", "--recursive", path])


def drop_snapshot(name, target="/mnt"):
    base = f"{target}/.snapshots/{name}"
    for part in SAVED.values():
        delete_subvolume(f"{base}/{part}")
    subprocess.run(["rmdir", base], capture_output=True)


def swap_in(top, name, parts=("@", "@home")):
    """With the whole filesystem mounted at top, make a restore point current.

    The replaced version is kept as <subvolume>.old until the next restore."""
    for sub in parts:
        source = f"{top}/@snapshots/{name}/{SAVED[sub]}"
        run(["btrfs", "subvolume", "show", source])
        delete_subvolume(f"{top}/{sub}.old")
        run(["mv", "--no-target-directory", f"{top}/{sub}", f"{top}/{sub}.old"])
        try:
            run(["btrfs", "subvolume", "snapshot", source, f"{top}/{sub}"])
        except DiskError:
            # Never leave the computer without a system to start.
            run(["mv", "--no-target-directory", f"{top}/{sub}.old", f"{top}/{sub}"])
            raise
    run(["btrfs", "filesystem", "sync", top])


def restore(layout, name, target="/mnt"):
    run(["umount", "--recursive", target])
    run(["mount", "-o", "subvolid=5", layout["device"], target])
    try:
        swap_in(target, name)
        for sub in SAVED:
            delete_subvolume(f"{target}/{sub}.old")
    finally:
        run(["umount", target])
        mount(layout, target)
