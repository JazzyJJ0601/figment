"""Detect hardware and choose drivers. Plain rules, no AI."""
import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

INTEL, AMD, NVIDIA = "8086", "1002", "10de"
VM_GPUS = {"1af4": "virtio", "1234": "qemu", "1b36": "qxl", "15ad": "vmware", "80ee": "virtualbox"}
# NVIDIA's current driver supports Turing (GTX 16xx / RTX 20xx) and newer.
NVIDIA_FIRST_SUPPORTED = 0x1E00


@dataclass
class Gpu:
    vendor: str
    device: str
    boot: bool = False

    @property
    def label(self):
        if self.vendor == NVIDIA:
            return "NVIDIA" if self.modern_nvidia else "NVIDIA (older)"
        return {INTEL: "Intel", AMD: "AMD"}.get(
            self.vendor, f"virtual ({VM_GPUS[self.vendor]})" if self.vendor in VM_GPUS else "unknown")

    @property
    def modern_nvidia(self):
        return self.vendor == NVIDIA and int(self.device, 16) >= NVIDIA_FIRST_SUPPORTED


@dataclass
class DriverPlan:
    packages: list = field(default_factory=list)
    packages_32bit: list = field(default_factory=list)
    early_kms: bool = True
    notes: list = field(default_factory=list)


def gpus(sysfs="/sys/bus/pci/devices"):
    found = []
    root = Path(sysfs)
    for dev in sorted(root.iterdir()) if root.is_dir() else []:
        try:
            # PCI class 0x03 covers VGA, 3D and other display controllers.
            if not (dev / "class").read_text().startswith("0x03"):
                continue
            boot = (dev / "boot_vga").read_text().strip() == "1" if (dev / "boot_vga").exists() else False
            found.append(Gpu((dev / "vendor").read_text().strip()[2:].lower(),
                             (dev / "device").read_text().strip()[2:].lower(), boot))
        except OSError:
            continue
    return found


def driver_plan(cards):
    """Every GPU present gets its driver, so hybrid laptops work too."""
    plan = DriverPlan(["mesa", "vulkan-icd-loader", "libva-utils", "vulkan-tools"],
                      ["lib32-mesa", "lib32-vulkan-icd-loader"])

    def add(*names, lib32=()):
        plan.packages += [n for n in names if n not in plan.packages]
        plan.packages_32bit += [n for n in lib32 if n not in plan.packages_32bit]

    for card in cards:
        if card.vendor == INTEL:
            add("vulkan-intel", "intel-media-driver", "libva-intel-driver", lib32=["lib32-vulkan-intel"])
        elif card.vendor == AMD:
            add("vulkan-radeon", lib32=["lib32-vulkan-radeon"])
        elif card.modern_nvidia:
            add("nvidia-open", "nvidia-utils", "nvidia-settings", "libva-nvidia-driver",
                lib32=["lib32-nvidia-utils"])
            # Stops nouveau from claiming the card before NVIDIA's driver loads.
            plan.early_kms = False
        elif card.vendor == NVIDIA:
            add("vulkan-nouveau", lib32=["lib32-vulkan-nouveau"])
            plan.notes.append("This older NVIDIA card is no longer supported by NVIDIA's current driver. "
                              "The open-source driver is used instead; games may run slower.")
        elif card.vendor in VM_GPUS:
            add("vulkan-swrast", lib32=["lib32-vulkan-swrast"])
        else:
            plan.notes.append(f"Unrecognised graphics card {card.vendor}:{card.device}; using generic drivers.")
    if not cards:
        add("vulkan-swrast")
        plan.notes.append("No graphics card was detected; using software graphics.")
    if len({c.vendor for c in cards}) > 1 and any(c.modern_nvidia for c in cards):
        add("nvidia-prime")
    return plan


def cpu_microcode(cpuinfo="/proc/cpuinfo"):
    text = Path(cpuinfo).read_text()
    if "GenuineIntel" in text:
        return ["intel-ucode"]
    return ["amd-ucode"] if "AuthenticAMD" in text else []


def live_disk():
    """The disk Figment booted from, which must never be offered as a target."""
    out = subprocess.run(["findmnt", "-no", "SOURCE", "/run/archiso/bootmnt"], capture_output=True, text=True)
    source = out.stdout.strip()
    if not source:
        return None
    parent = subprocess.run(["lsblk", "-no", "PKNAME", source], capture_output=True, text=True).stdout.split()
    return "/dev/" + parent[0] if parent else source


# --tree matters: without it, lsblk lists partitions beside their disk instead of
# inside it, and a disk full of files would look empty.
LSBLK = ["lsblk", "--json", "--bytes", "--tree", "-o",
         "PATH,TYPE,SIZE,MODEL,RO,RM,PTTYPE,PARTLABEL,FSTYPE,LABEL,UUID,MOUNTPOINTS"]


def disks(exclude=None):
    return parse_disks(subprocess.run(LSBLK, capture_output=True, text=True, check=True).stdout, exclude)


def in_use(node):
    """Mounted anywhere below, including inside encryption or RAID."""
    return any(node.get("mountpoints") or []) or any(in_use(c) for c in node.get("children") or [])


def parse_disks(text, exclude=None):
    usable, devices = [], json.loads(text)["blockdevices"]
    if any(d["type"] == "part" for d in devices):
        raise RuntimeError("Could not tell which partitions belong to which disk.")
    for d in devices:
        name = os.path.basename(d["path"])
        if d["type"] != "disk" or d["ro"] or d["path"] == exclude or name.startswith(("zram", "loop", "fd", "ram")):
            continue
        parts = d.get("children") or []
        if not in_use(d) and d["size"] >= 20 * 10**9:
            usable.append({"path": d["path"], "size": d["size"], "model": (d.get("model") or "Disk").strip(),
                           "windows": any(p.get("fstype") in ("ntfs", "BitLocker") for p in parts),
                           "bitlocker": any(p.get("fstype") == "BitLocker" for p in parts),
                           "has_data": bool(parts or d.get("fstype") or d.get("pttype"))})
    return usable


def is_uefi():
    return Path("/sys/firmware/efi").exists()


def memory_gb():
    kb = int(Path("/proc/meminfo").read_text().split()[1])
    return round(kb / 1024 / 1024, 1)


def can_render():
    """Enough processor and memory to model and render a wallpaper in a few minutes."""
    return (os.cpu_count() or 1) >= 6 and memory_gb() >= 11  # a 4K render peaks near 5 GB


def is_laptop():
    return any(p.name.startswith("BAT") for p in Path("/sys/class/power_supply").glob("*"))
