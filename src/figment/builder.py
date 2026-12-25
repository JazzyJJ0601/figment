"""Builds the approved OS, one checked milestone at a time."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import disks, hardware, prompts
from .agents import CLI_DIR, SETUP_HOME, AgentError
from .blueprint import Invalid, check_plan, check_review, to_toml

BASE = ["base", "linux", "linux-firmware", "btrfs-progs", "dosfstools", "cryptsetup", "sudo", "networkmanager",
        "nano", "man-db", "git", "nodejs", "npm", "python", "bubblewrap", "zram-generator", "terminus-font",
        "pciutils", "usbutils", "bash-completion"]
SOUND = ["pipewire", "pipewire-alsa", "pipewire-pulse", "pipewire-jack", "wireplumber", "alsa-utils", "sof-firmware",
         "rtkit", "noto-fonts", "noto-fonts-emoji", "xdg-user-dirs"]
GUARDED = ["/etc/fstab", "/etc/crypttab", "/etc/sudoers", "/etc/sudoers.d/figment", "/etc/pacman.conf",
           "/etc/mkinitcpio.conf", "/etc/mkinitcpio.conf.d/figment.conf", "/boot/loader/loader.conf",
           "/boot/loader/entries/figment.conf", "/boot/loader/entries/windows.conf", "/boot/windows.nsh"]
MILESTONES = ["Prepare disk", "Base system", "Boot loader", "Your account", "Graphics and sound", "Desktop",
              "Look and feel", "Your apps", "Built-in helper", "Self-test"]
# How often the AI looks at real screenshots of each part and improves it.
REVIEWS = {"look": 3, "apps": 1}
STATE = "var/lib/figment/state.json"
# Enough to configure a system, not enough to mount disks or load modules.
DROPPED = ["CAP_SYS_ADMIN", "CAP_MKNOD", "CAP_SYS_RAWIO", "CAP_SYS_MODULE", "CAP_SYS_BOOT", "CAP_SYS_PTRACE",
           "CAP_NET_ADMIN", "CAP_SYS_TIME"]


class BuildError(RuntimeError):
    pass


def small(picture):
    """A JPEG copy, because a photographic PNG can be too big to send."""
    jpg = str(Path(picture).with_suffix(".jpg"))
    made = subprocess.run(["magick", picture, "-quality", "92", jpg], capture_output=True).returncode == 0
    return jpg if made else picture


class Builder:
    def __init__(self, blueprint, facts, agent, screen, secrets=None, layout=None, done=0, target="/mnt"):
        self.b, self.facts, self.agent, self.screen = blueprint, facts, agent, screen
        self.secrets, self.layout, self.done = secrets or {}, layout, done
        self.target, self.leftovers = Path(target), []
        self.made = {"files": [], "commands": []}    # what the AI has written so far
        self.user = facts["user"]
        self.steps = [self.disk, self.base, self.boot, self.account, self.graphics, self.desktop, self.look,
                      self.apps, self.helper, self.selftest]

    # Running things

    def host(self, args, stdin=None, timeout=3600):
        """Trusted commands only. Output goes to the log."""
        self.screen.note("$ " + " ".join(args)[:200])
        p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace")
        lines, end = [], time.time() + timeout
        try:
            if stdin:
                p.stdin.write(stdin)
            p.stdin.close()
        except BrokenPipeError:
            pass
        for line in p.stdout:
            line = re.sub(r"\033\[[0-9;?]*[a-zA-Z]", "", line.rstrip())
            if line:
                lines.append(line)
                self.screen.note("  " + line[:300])
            if time.time() > end:
                p.kill()
                raise BuildError(f"{args[0]} took too long")
        if p.wait():
            raise BuildError("\n".join(lines[-25:]) or f"{args[0]} failed")
        return "\n".join(lines)

    def box(self, args, user=None, stdin=None, trusted=True, env=None, timeout=3600, binds=()):
        """Run inside the new system, with no view of any disk."""
        cmd = ["bwrap", "--bind", str(self.target), "/", "--dev", "/dev", "--proc", "/proc", "--ro-bind", "/sys",
               "/sys", "--tmpfs", "/run", "--perms", "1777", "--tmpfs", "/tmp", "--perms", "1777",
               "--tmpfs", "/dev/shm", "--chdir", "/", "--ro-bind", os.path.realpath("/etc/resolv.conf"),
               "/etc/resolv.conf", "--unshare-pid", "--unshare-ipc", "--die-with-parent", "--new-session",
               "--cap-add", "ALL"]
        for source, dest in binds:
            cmd += ["--bind", str(source), dest]
        for cap in [] if trusted else DROPPED:
            cmd += ["--cap-drop", cap]
        cmd += ["--clearenv", "--setenv", "PATH", "/usr/local/bin:/usr/bin", "--setenv", "LANG", "C.UTF-8",
                "--setenv", "HOME", f"/home/{user}" if user else "/root"]
        for k, v in (env or {}).items():
            cmd += ["--setenv", k, v]
        prefix = ["runuser", "-u", user, "--"] if user else []
        limit = ["timeout", "--kill-after=10", str(timeout)]
        return self.host(cmd + limit + prefix + args, stdin, timeout + 60)

    def write(self, path, text, mode=0o644):
        p = self.target / path.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        p.chmod(mode)

    def install(self, packages):
        if packages:
            # Nothing else installs here, so a lock can only be left over from a power cut.
            (self.target / "var/lib/pacman/db.lck").unlink(missing_ok=True)
            self.box(["stdbuf", "-oL", "pacman", "-S", "--noconfirm", "--needed", "--disable-sandbox", "--", *packages])

    def enable(self, *services):
        self.box(["systemctl", "enable", *services])

    # The run

    def build(self):
        for i, (name, step) in enumerate(zip(MILESTONES, self.steps)):
            if i < self.done:
                self.screen.complete(i, name + " (already done)")
                continue
            while self.screen.pause.is_set():
                self.screen.activity("Paused. Press S to carry on.")
                time.sleep(0.3)
            self.screen.activity(name)
            self.screen.note(f"== {name}")
            text = step() or name
            self.done = i + 1
            self.save()
            self.screen.complete(i, text)
        self.screen.activity("All done")
        return self.leftovers

    def save(self):
        self.write(STATE, json.dumps({"done": self.done, "total": len(MILESTONES), "blueprint": self.b,
                                      "facts": self.facts, "leftovers": self.leftovers, "made": self.made}), 0o600)

    def disk(self):
        self.screen.activity("Setting up the disk")
        self.layout = disks.prepare(self.facts["disk"], self.facts["erase"], self.secrets.get("disk"),
                                    str(self.target))
        return "Disk ready" + (" and encrypted" if self.layout["luks"] else "")

    def base(self):
        self.screen.activity("Setting up package verification")
        self.write("/etc/vconsole.conf", f"KEYMAP={self.facts['keymap']}\nFONT=ter-v16b\n")
        hooks = "base systemd modconf " + ("kms " if self.facts["early_kms"] else "") + \
            "keyboard sd-vconsole block " + ("sd-encrypt " if self.layout["luks"] else "") + "filesystems fsck"
        # In place first, so the kernel's first boot image is already right.
        self.write("/etc/mkinitcpio.conf.d/figment.conf", f"HOOKS=({hooks})\n")
        # Fresh signing keys per install, so every package is verified. pacstrap
        # copies them into the new system.
        self.host(["pacman-key", "--init"])
        self.host(["pacman-key", "--populate", "archlinux"])
        self.screen.activity("Downloading the base system")
        # stdbuf keeps the package names on screen current.
        self.host(["stdbuf", "-oL", "pacstrap", str(self.target), *BASE, *hardware.cpu_microcode()])
        conf = (self.target / "etc/pacman.conf").read_text()
        if self.facts["needs_32bit"]:
            conf = re.sub(r"#\[multilib\]\n#Include", "[multilib]\nInclude", conf)
        (self.target / "etc/pacman.conf").write_text(conf)
        fstab = self.host(["genfstab", "-U", str(self.target)])
        # subvolid would pin the old copy after a restore; the name is enough.
        self.write("/etc/fstab", re.sub(r"subvolid=\d+,", "", fstab) + "\n")
        lang = self.facts["locale"]
        self.write("/etc/locale.gen", f"en_US.UTF-8 UTF-8\n{lang} UTF-8\n")
        self.write("/etc/locale.conf", f"LANG={lang}\n")
        self.write("/etc/hostname", self.facts["hostname"] + "\n")
        self.write("/etc/systemd/zram-generator.conf", "[zram0]\nzram-size = min(ram / 2, 8192)\n")
        self.box(["ln", "-sf", f"/usr/share/zoneinfo/{self.facts['timezone']}", "/etc/localtime"])
        self.box(["locale-gen"])
        self.box(["pacman", "-Sy", "--disable-sandbox"])
        # The graphics driver resets the console font's character map at start.
        # Cosmetic, so a refusal ("-") is not a failure.
        self.write("/etc/systemd/system/figment-font.service",
                   "[Unit]\nDescription=Console font\nAfter=systemd-vconsole-setup.service\n"
                   "Before=display-manager.service getty.target\n\n[Service]\nType=oneshot\n"
                   "ExecStart=-/usr/bin/setfont -C /dev/tty1 ter-v16b\n\n"
                   "[Install]\nWantedBy=multi-user.target\n")
        self.enable("figment-font", "NetworkManager", "systemd-timesyncd", "fstrim.timer")
        saved = Path("/etc/NetworkManager/system-connections")
        if saved.is_dir():
            for f in saved.glob("*.nmconnection"):
                self.write(f"/etc/NetworkManager/system-connections/{f.name}", f.read_text(), 0o600)
        return "Base system installed"

    def boot(self):
        self.screen.activity("Making it bootable")
        if self.layout["luks"]:
            root = f"rd.luks.name={self.layout['luks']}={disks.MAPPER} root=/dev/mapper/{disks.MAPPER}"
        else:
            uuid = self.host(["blkid", "-s", "UUID", "-o", "value", self.layout["device"]]).strip()
            root = f"root=UUID={uuid}"
        self.host(["bootctl", f"--esp-path={self.target}/boot", "install"])
        windows = disks.windows_loader(self.layout["efi"])
        if windows:
            # Started from its own untouched partition through the UEFI shell, which can see every disk.
            self.install(["edk2-shell"])
            # Not at the top as shellx64.efi, or it would appear in the menu by itself.
            (self.target / "boot/EFI/figment").mkdir(parents=True, exist_ok=True)
            shutil.copy(self.target / "usr/share/edk2-shell/x64/Shell_Full.efi", self.target / "boot/EFI/figment/shell.efi")
            self.write("/boot/windows.nsh", disks.WINDOWS_SCRIPT)
            self.write("/boot/loader/entries/windows.conf", "title Windows\nsort-key zz-windows\nefi /EFI/figment/shell.efi\n"
                       "options -nointerrupt -nomap -noversion windows.nsh\n")
            # Windows keeps the hardware clock in local time. Doing the same stops the two disagreeing.
            self.write("/etc/adjtime", "0.0 0 0.0\n0\nLOCAL\n")
        self.write("/boot/loader/loader.conf", f"default figment.conf\ntimeout {8 if windows else 2}\n"
                   "console-mode max\neditor no\n")
        ucode = "".join(f"initrd /{p}.img\n" for p in hardware.cpu_microcode())
        self.write("/boot/loader/entries/figment.conf",
                   f"title {self.b['name']}\nsort-key a-figment\nlinux /vmlinuz-linux\n{ucode}initrd /initramfs-linux.img\n"
                   f"options {root} rootflags=subvol=@ rw quiet{self.facts.get('kernel_extra', '')}\n")
        self.box(["mkinitcpio", "-P"])
        return "It can start by itself"

    def account(self):
        self.screen.activity(f"Creating {self.user}'s account")
        exists = subprocess.run(["grep", "-q", f"^{self.user}:", str(self.target / "etc/passwd")]).returncode == 0
        if not exists:
            self.box(["useradd", "--create-home", "--groups", "wheel", "--shell", "/bin/bash", self.user])
        self.box(["chpasswd"], stdin=f"{self.user}:{self.secrets['user']}\n")
        # Root has no password of its own; sudo asks for the user's.
        self.box(["passwd", "--lock", "root"])
        self.write("/etc/sudoers.d/figment", "Defaults lecture=never\n%wheel ALL=(ALL:ALL) ALL\n", 0o440)
        self.box(["visudo", "--check"])
        return "Account created"

    def graphics(self):
        plan = self.facts["drivers"]
        names = ", ".join(self.facts["gpus"]) or "generic"
        self.screen.activity(f"Installing drivers for {names} graphics")
        packages = plan["packages"] + (plan["packages_32bit"] if self.facts["needs_32bit"] else [])
        extra = ["bluez", "bluez-utils"] if self.b["bluetooth"] else []
        extra += ["cups", "cups-pk-helper"] if self.b["printing"] else []
        extra += ["ufw"] if self.b["firewall"] else []
        self.install(packages + SOUND + extra)
        self.box(["mkinitcpio", "-P"])
        self.box(["systemctl", "--global", "enable", "pipewire.socket", "pipewire-pulse.socket", "wireplumber"])
        if self.b["bluetooth"]:
            self.enable("bluetooth")
        if self.b["printing"]:
            self.enable("cups.socket")
        if self.b["firewall"]:
            self.write("/etc/ufw/ufw.conf", "ENABLED=yes\nLOGLEVEL=low\n")
            self.enable("ufw")
        self.leftovers += plan["notes"]
        self.screen.peek("your graphics", [f"Drivers for {names}", "Sound through PipeWire", *plan["notes"]])
        return f"Drivers for {names}"

    # Milestones the AI designs

    def fingerprint(self):
        marks = {}
        for path in GUARDED:
            p = self.target / path.lstrip("/")
            marks[path] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None
        for line in (self.target / "etc/shadow").read_text().splitlines():
            if line.split(":")[0] in ("root", self.user):
                marks["login " + line.split(":")[0]] = line
        return marks

    def apply(self, plan):
        before = self.fingerprint()
        if plan["packages"]:
            self.screen.activity(plan["summary"] or "Installing packages")
            missing = []
            for p in plan["packages"]:
                try:
                    self.box(["pacman", "-Sp", "--disable-sandbox", "--", p])
                except BuildError:
                    missing.append(p)
            if missing:
                raise BuildError("These packages do not exist in the Arch repositories: " + ", ".join(missing))
            self.install(plan["packages"])
        home = f"/home/{self.user}/"
        for f in plan["files"]:
            self.screen.activity(f"Writing {f['path']}")
            script = 'mkdir -p "$(dirname "$1")" && cat > "$1" && chmod "$2" "$1"'
            self.box(["sh", "-c", script, "sh", f["path"], "755" if f["executable"] else "644"], stdin=f["content"],
                     user=self.user if f["path"].startswith(home) else None, trusted=False)
        for c in plan["commands"]:
            self.screen.activity("Running a setup step")
            self.box(["bash", "-euo", "pipefail", "-c", c], trusted=False,
                     timeout=3600 if self.facts.get("wallpaper_3d") else 900)
        for s in plan["services"]:
            self.enable(s)
        self.box(["chown", "-R", f"{self.user}:{self.user}", f"/home/{self.user}"])
        changed = [k for k, v in self.fingerprint().items() if before.get(k) != v]
        if changed:
            raise BuildError("The plan changed files Figment protects: " + ", ".join(changed))

    def design(self, slug, brief, check, attempts=4):
        """Ask for a plan, apply it, check it. Undo and ask again on failure."""
        point, problem = f"before-{slug}", ""
        if disks.has_snapshot(point, str(self.target)):
            # This part was cut short, perhaps halfway through installing something.
            self.screen.activity("Rewinding to before the interruption")
            disks.restore(self.layout, point, str(self.target))
        else:
            disks.snapshot(point, str(self.target))
        for attempt in range(attempts):
            self.screen.activity(f"{self.agent.name} is designing this part" if not attempt else
                                 f"{self.agent.name} is fixing a problem (try {attempt + 1})")
            plan = self.agent.ask(prompts.milestone(brief, self.b, self.facts, self.installed(), problem,
                                                     self.so_far()), check_plan)
            try:
                self.apply(plan)
                check()
            except (BuildError, Invalid) as e:
                problem = str(e)[-3000:]
                self.screen.note("!! " + problem)
                self.screen.activity("Undoing that attempt")
                disks.restore(self.layout, point, str(self.target))
                continue
            self.remember(plan)
            pictures = self.screenshot(slug, plan["preview"]) if plan["preview"] else []
            self.show(slug, plan["peek"], pictures)
            if pictures and self.agent.can_see:
                self.polish(slug, brief, check, plan, pictures)
            return plan["summary"]
        raise BuildError(f"{self.agent.name} could not finish this part. Last problem:\n{problem}")

    def show(self, slug, peek, pictures):
        self.screen.peek(peek["title"], peek["lines"], self.b["palette"] if slug in ("desktop", "look") else (),
                         pictures[-1] if pictures else None)

    def remember(self, plan):
        self.made["files"] += [f["path"] for f in plan["files"] if f["path"] not in self.made["files"]]
        self.made["commands"] += plan["commands"]

    def so_far(self):
        files, room = {}, 150_000
        for path in self.made["files"]:
            p = self.target / path.lstrip("/")
            # A link could lead out of the new system, so only plain files are read.
            if p.is_file() and p.resolve() == self.target.resolve() / path.lstrip("/"):
                text = p.read_text(errors="replace")
                if len(text) <= room:
                    files[path], room = text, room - len(text)
        return prompts.made(files, self.made["commands"])

    def polish(self, slug, brief, check, plan, pictures):
        """Show the AI its own work and let it improve it. The working version is always kept."""
        point, preview, problem = f"polish-{slug}", plan["preview"], ""
        for again in range(REVIEWS.get(slug, 0)):
            self.screen.activity(f"{self.agent.name} is looking at the result with fresh eyes")
            try:
                better = self.agent.ask(prompts.review(brief, self.b, self.facts, self.installed(), self.so_far(),
                                                       problem), check_review, pictures=[small(p) for p in pictures])
            except AgentError as e:
                self.screen.note(f"No review this time: {e}")
                return
            if better is None:
                return
            disks.snapshot(point, str(self.target))
            try:
                self.apply(better)
                check()
                preview = better["preview"] or preview
                shots = self.screenshot(f"{slug}-{again + 2}", preview)
                if not shots:
                    raise BuildError("The desktop no longer started for its screenshot.")
            except (BuildError, Invalid) as e:
                problem = str(e)[-3000:]
                self.screen.note("!! " + problem)
                self.screen.activity("Keeping the earlier version")
                disks.restore(self.layout, point, str(self.target))
                continue
            problem, pictures = "", shots
            self.remember(better)
            self.show(slug, better["peek"], pictures)

    def installed(self):
        return self.box(["pacman", "-Qqe"]).split()

    def check_desktop(self):
        if not (self.target / "etc/systemd/system/display-manager.service").is_symlink():
            raise BuildError("No login screen is enabled. Enable a display manager such as greetd, sddm, gdm, "
                             "lightdm or ly so that display-manager.service exists.")
        sessions = [p for d in ("wayland-sessions", "xsessions") for p in
                    (self.target / "usr/share" / d).glob("*.desktop")]
        if not sessions:
            raise BuildError("No desktop session is installed in /usr/share/wayland-sessions or /usr/share/xsessions.")

    def desktop(self):
        return self.design("desktop", prompts.DESKTOP, self.check_desktop)

    def look(self):
        text = self.design("look", prompts.LOOK, self.check_desktop)
        if self.facts.get("wallpaper_3d") and "blender" in self.installed() and "blender" not in json.dumps(self.b).lower():
            self.screen.activity("Tidying up after the wallpaper")
            self.box(["pacman", "-Rns", "--noconfirm", "blender"])
        return text

    def apps(self):
        return self.design("apps", prompts.APPS, self.check_desktop)

    def screenshot(self, slug, preview):
        """Start the new desktop off-screen and photograph it. Failure is fine."""
        self.screen.activity("Taking a sneak peek")
        tools = {"wlroots": ["grim", "wlr-randr"], "x11": ["xorg-server-xvfb", "imagemagick"]}[preview["kind"]]
        shot, busy = "/run/peek/1.png", "/run/peek/2.png"
        scene = f"({preview['scene']}\n) >/dev/null 2>&1 & sleep 9; " if preview["scene"].strip() else ""
        inside = {
            # The screen starts small, so enlarge it before anything opens and measures it.
            "wlroots": f"({preview['command']}) & for i in $(seq 400); do sleep 0.05; "
                       "s=$(ls $XDG_RUNTIME_DIR | grep -m1 -E '^wayland-[0-9]+$') && break; done; "
                       "export WAYLAND_DISPLAY=$s; for i in $(seq 100); do "
                       "o=$(wlr-randr | head -n1 | cut -d' ' -f1) && [ \"$o\" ] && "
                       "wlr-randr --output $o --custom-mode 1920x1080 && break; sleep 0.05; done; "
                       f"sleep 8; grim {shot}; " + (f"{scene} grim {busy}" if scene else ""),
            "x11": "Xvfb :7 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:7; "
                   f"({preview['command']}) & sleep 9; import -window root {shot}; "
                   + (f"{scene} import -window root {busy}" if scene else ""),
        }[preview["kind"]]
        script = "install -d -m 700 -o \"$1\" /run/peek && " \
                 'timeout 100 runuser -u "$1" -- env HOME="/home/$1" XDG_RUNTIME_DIR=/run/peek ' \
                 'dbus-run-session -- bash -c "$2" >/run/peek.log 2>&1; ' \
                 f'[ -s {shot} ] || {{ tail -n 15 /run/peek.log; exit 1; }}; ' \
                 'for i in /run/peek/[12].png; do echo "PNG:$(base64 -w0 $i)"; done'
        env = {"WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1"}
        # Apps leave traces when they are photographed and cut off, so they get a copy of the home folder.
        home, copy = f"/home/{self.user}", self.target / "var/tmp/figment-home"
        try:
            self.install(tools)
            shutil.rmtree(copy, ignore_errors=True)
            self.host(["cp", "-a", "--reflink=auto", str(self.target / home[1:]), str(copy)])
            out = self.box(["bash", "-c", script, "sh", self.user, inside], trusted=False, env=env, timeout=130,
                           binds=[(copy, home)])
            pictures = []
            for n, line in enumerate(x[4:] for x in out.splitlines() if x.startswith("PNG:")):
                data = base64.b64decode(line, validate=True)
                if data.startswith(b"\x89PNG"):
                    path = Path("/run/figment") / f"peek-{slug}-{n + 1}.png"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    pictures.append(str(path))
            return pictures
        except (BuildError, ValueError, IndexError) as e:
            self.screen.note(f"No screenshot this time: {str(e)[-900:]}")
            return []
        finally:
            shutil.rmtree(copy, ignore_errors=True)

    # Finishing

    def helper(self):
        self.screen.activity("Adding your built-in helper")
        here = Path(__file__).parent
        lib = self.target / "usr/lib/figment/figment"
        shutil.copytree(here, lib, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        self.write("/usr/local/bin/figment",
                   "#!/bin/sh\nexec env PYTHONPATH=/usr/lib/figment python3 -m figment.helper \"$@\"\n", 0o755)
        self.write("/usr/share/applications/figment.desktop",
                   "[Desktop Entry]\nType=Application\nName=Figment Helper\n"
                   "Comment=Ask your AI to fix or change this computer\nExec=figment\nTerminal=true\n"
                   "Icon=utilities-terminal\nCategories=System;\n")
        self.write("/etc/systemd/system/figment-check.service",
                   "[Unit]\nDescription=Figment health check\nAfter=graphical.target\n\n[Service]\nType=oneshot\n"
                   "ExecStartPre=/usr/bin/sleep 20\nExecStart=/usr/local/bin/figment check --save\n\n"
                   "[Install]\nWantedBy=graphical.target\n")
        self.enable("figment-check")
        self.write("/etc/figment/dream.toml", to_toml(self.b))
        self.write("/etc/figment/agent", self.agent.key + "\n")
        guide = prompts.helper_guide(self.b, self.facts)
        for name in ("CLAUDE.md", "AGENTS.md"):
            self.write(f"/etc/figment/{name}", guide)
        if self.agent.package:
            self.screen.activity(f"Installing {self.agent.name} in your new OS")
            self.box(self.agent.install_command())
            if not (self.target / CLI_DIR.lstrip("/") / "bin" / self.agent.command).exists():
                raise BuildError(f"{self.agent.name} did not install.")
        if self.facts.get("keep_login"):
            for item in self.agent.credentials:
                source, dest = Path(SETUP_HOME, item), self.target / "root" / item
                if source.is_dir():
                    shutil.copytree(source, dest, dirs_exist_ok=True, symlinks=True)
                elif source.is_file():
                    self.write(f"/root/{item}", source.read_text(), 0o600)
            if self.agent.secret_env:
                self.write("/root/.config/figment/env.json", json.dumps(self.agent.secret_env), 0o600)
        return "Helper ready: just run figment"

    def problems(self):
        found, t = [], self.target
        for path in ("boot/vmlinuz-linux", "boot/initramfs-linux.img", "boot/loader/entries/figment.conf",
                     "boot/EFI/BOOT/BOOTX64.EFI", "usr/local/bin/figment"):
            if not (t / path).is_file():
                found.append(f"/{path} is missing")
        checks = [(["findmnt", "--verify", "--tab-file", "/etc/fstab"], "fstab"),
                  (["pacman", "-Dk"], "package dependencies"),
                  (["visudo", "--check"], "sudo rules"),
                  (["systemctl", "is-enabled", "NetworkManager"], "network service"),
                  (["figment", "--version"], "Figment helper")]
        for args, label in checks:
            # The sandbox hides disks, which this check needs to see.
            try:
                if label == "fstab":
                    self.host(["arch-chroot", str(t), *args])
                else:
                    self.box(args)
            except BuildError as e:
                found.append(f"{label}: {str(e)[-400:]}")
        try:
            self.check_desktop()
        except BuildError as e:
            found.append(str(e))
        if any("nvidia-open" == p for p in self.facts["drivers"]["packages"]):
            if not list((t / "usr/lib/modules").glob("*/**/nvidia.ko*")):
                found.append("The NVIDIA driver module is missing")
        return found

    def selftest(self):
        self.screen.activity("Checking everything")
        found = self.problems()
        if found:
            def recheck():
                left = self.problems()
                if left:
                    raise BuildError("\n".join(left))
            try:
                self.design("repair", prompts.REPAIR + "\n".join(found), recheck, attempts=2)
                found = []
            except (BuildError, AgentError):
                self.leftovers += found
        for p in ("desktop", "look", "apps", "repair"):
            disks.drop_snapshot(f"before-{p}", str(self.target))
            disks.drop_snapshot(f"polish-{p}", str(self.target))
        if any(x in " ".join(found) for x in ("/boot/", "fstab")):
            raise BuildError("It would not start properly yet:\n" + "\n".join(found))
        disks.snapshot("first-day", str(self.target))
        return "All checks passed" if not self.leftovers else f"Finished with {len(self.leftovers)} thing(s) to know"
