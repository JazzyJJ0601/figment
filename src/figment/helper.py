"""The `figment` command on a finished system: an AI with root, plus undo."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import __version__, disks, hardware
from .agents import ALL, CLI_DIR
from .ui import BACK, Terminal

HOME = Path("/etc/figment")
HEALTH = Path("/var/lib/figment/health.json")
KEEP = 8


def sh(*args):
    return subprocess.run(args, capture_output=True, text=True)


def health():
    """Things that look wrong right now."""
    found = []
    for line in sh("systemctl", "--failed", "--plain", "--no-legend").stdout.splitlines():
        found.append(f"Service failed to start: {line.split()[0]}")
    if sh("systemctl", "is-active", "NetworkManager").stdout.strip() != "active":
        found.append("The network service is not running")
    pci = sh("lspci", "-k", "-d", "::03xx").stdout
    for block in re.split(r"\n(?=\S)", pci.strip()):
        if block and "Kernel driver in use" not in block:
            found.append("No driver is running for: " + block.splitlines()[0].split(": ", 1)[-1])
    if any(g.modern_nvidia for g in hardware.gpus()) and sh("nvidia-smi").returncode:
        found.append("The NVIDIA driver is installed but not responding")
    if Path("/proc/asound/cards").exists() and "no soundcards" in Path("/proc/asound/cards").read_text():
        found.append("No sound card was found")
    if sh("df", "--output=pcent", "/").stdout.split()[-1].rstrip("%").isdigit() and \
            int(sh("df", "--output=pcent", "/").stdout.split()[-1].rstrip("%")) > 92:
        found.append("The disk is almost full")
    return found


def save_health(found):
    HEALTH.parent.mkdir(parents=True, exist_ok=True)
    HEALTH.write_text(json.dumps({"checked": time.strftime("%Y-%m-%d %H:%M"), "problems": found}, indent=2))


def points():
    base = Path("/.snapshots")
    return sorted((p.name for p in base.iterdir() if (p / "root").is_dir()), reverse=True) if base.is_dir() else []


def save_point():
    name = time.strftime("%Y%m%d-%H%M%S")
    disks.snapshot(name, "")
    for old in [p for p in points() if p[0].isdigit()][KEEP:]:
        disks.drop_snapshot(old, "")
    return name


def undo(name):
    """Put system files back. Personal files are left as they are now."""
    source = sh("findmnt", "-no", "SOURCE", "/").stdout.strip().split("[")[0]
    with tempfile.TemporaryDirectory() as top:
        disks.run(["mount", "-o", "subvolid=5", source, top])
        try:
            disks.swap_in(top, name, parts=("@",))
            root = f"{top}/@"
            # The kernel lives outside the restore point, so bring it back in step.
            kernels = [k for k in Path(root, "usr/lib/modules").glob("*/vmlinuz")
                       if (k.parent / "pkgbase").read_text().strip() == "linux"]
            if kernels:
                disks.run(["cp", str(kernels[0]), "/boot/vmlinuz-linux"])
                disks.run(["bwrap", "--bind", root, "/", "--bind", "/boot", "/boot", "--dev", "/dev", "--proc", "/proc",
                           "--ro-bind", "/sys", "/sys", "--tmpfs", "/run", "--perms", "1777", "--tmpfs", "/tmp", "mkinitcpio", "-P"])
        finally:
            disks.run(["umount", top])


def agent():
    key = (HOME / "agent").read_text().strip()
    a = ALL.get(key, ALL["claude"])()
    saved = Path("/root/.config/figment/env.json")
    if saved.is_file():
        a.secret_env = json.loads(saved.read_text())
    return a


def talk(request=""):
    a = agent()
    if not Path(CLI_DIR, "bin", a.command).exists():
        print(f"Installing {a.name}...")
        subprocess.run(a.install_command(), check=True)
    print("\033[2J\033[HSaving a restore point...")
    save_point()
    args = [a.command]
    if request:
        args += ["-i", request] if a.key == "antigravity" else [request]
    if a.key == "antigravity" and a.secret_env:
        args[1:1] = ["--settings", '{"modelProvider": "gemini"}']
    return subprocess.run(args, cwd=HOME, env={**a.env(), "HOME": "/root", "NO_COLOR": ""}).returncode


def menu():
    t = Terminal()
    while True:
        found = health()
        save_health(found)
        note = "Everything looks healthy." if not found else "Found: " + "; ".join(found[:3])
        options = ["Ask for anything", "Fix what is wrong" if found else "Give it a full check-up",
                   "Undo to an earlier point", "Switch AI", "Close"]
        pick = t.choose("What would you like to do?", options, "helper", note, back=False)
        if pick == 0:
            talk()
        elif pick == 1:
            talk("Look at /var/lib/figment/health.json and the system logs, then explain and fix anything that is wrong.")
        elif pick == 2:
            names = points()
            chosen = t.choose("Go back to which point?", names, "undo",
                              "System files and settings go back. Your personal files stay as they are.") \
                if names else BACK
            if isinstance(chosen, int):
                try:
                    t.busy("Going back...", lambda: undo(names[chosen]), "undo")
                    t.message("Done", "Restart the computer to finish.")
                except disks.DiskError as e:
                    t.message("That did not work", str(e), "undo")
        elif pick == 3:
            keys = list(ALL)
            chosen = t.choose("Which AI?", [ALL[k].name for k in keys], "helper")
            if isinstance(chosen, int):
                (HOME / "agent").write_text(keys[chosen] + "\n")
                Path("/root/.config/figment/env.json").unlink(missing_ok=True)
        else:
            return


def main():
    args = sys.argv[1:]
    if args == ["--version"]:
        print(__version__)
        return 0
    if args[:1] in (["-h"], ["--help"]):
        print("figment                 open the helper\nfigment ask <request>   ask your AI, with full access\n"
              "figment check           look for problems\nfigment undo [point]    go back to an earlier point")
        return 0
    if os.geteuid():
        # sudo asks for the person's own password: root is never open to every app.
        os.execvp("sudo", ["sudo", "-p", "Your password, so Figment can make changes: ",
                             "/usr/local/bin/figment", *args])
    if not args:
        menu()
    elif args[0] == "ask":
        return talk(" ".join(args[1:]))
    elif args[0] == "check":
        found = health()
        save_health(found)
        if "--save" not in args:
            print("\n".join("- " + f for f in found) or "Everything looks healthy.")
    elif args[0] == "undo":
        names = points()
        name = args[1] if len(args) > 1 else (names[0] if names else "")
        if name not in names:
            print("Points: " + ", ".join(names))
            return 1
        undo(name)
        print("Done. Restart to finish.")
    else:
        print("Unknown command. Try figment --help")
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (disks.DiskError, OSError, subprocess.CalledProcessError) as e:
        sys.exit(f"That did not work: {e}")
    finally:
        if sys.stdout.isatty() and len(sys.argv) == 1:
            print("\033[?25h", end="")
