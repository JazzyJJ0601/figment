"""The journey from a blank screen to a finished OS."""
import json
import os
import pty
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import disks, hardware, prompts
from .agents import ALL, SETUP_HOME, AgentError, sandbox
from .blueprint import TOPICS, check_blueprint, check_question, to_toml
from .builder import MILESTONES, STATE, Builder
from .ui import ACCENT, BACK, BOLD, DIM, RESET, SURPRISE, BuildScreen, Terminal, colour_block, load_font, show_picture

ROOM_WINDOWS = """Your files stay where they are. In Windows:

1. Back up anything you could not bear to lose.
2. Right-click the Start button and choose Disk Management.
3. Right-click your C: drive and choose Shrink Volume.
4. Enter 60000 or more (that is 60 GB), then choose Shrink.
5. Leave the new space empty. Do not make a drive letter for it.
6. Choose Restart, not Shut down, so Windows lets go of the disk. Then start Figment again.

Figment will then offer that free space."""
ROOM_OTHER = """This disk is in use and has less than 20 GB of free space. Shrink a partition with the tools of the system that \
is on it, leave the space empty, and start Figment again. Figment will then offer it."""
BITLOCKER = """This Windows disk is encrypted with BitLocker. Figment does not touch it, but Windows may ask for its recovery \
key once after the change. You can find the key at aka.ms/myrecoverykey. Make sure you have it before you carry on."""
QR = "/run/figment-qr.png"
KEYMAPS = [("English (US)", "us", "en_US.UTF-8"), ("English (UK)", "uk", "en_GB.UTF-8"),
           ("German", "de-latin1", "de_DE.UTF-8"), ("French", "fr-latin1", "fr_FR.UTF-8"),
           ("Spanish", "es", "es_ES.UTF-8"), ("Italian", "it", "it_IT.UTF-8"),
           ("Portuguese (Brazil)", "br-abnt2", "pt_BR.UTF-8"), ("Polish", "pl", "pl_PL.UTF-8"),
           ("Swedish", "sv-latin1", "sv_SE.UTF-8"), ("Dvorak (US)", "dvorak", "en_US.UTF-8")]


def cmdline(key):
    m = re.search(rf"(?:^|\s)figment\.{key}=(\S+)", Path("/proc/cmdline").read_text())
    return m.group(1) if m else None


def online():
    return subprocess.run(["curl", "-fsS", "-m", "8", "-o", "/dev/null",
                           "https://geo.mirror.pkgbuild.com/lastsync"], capture_output=True).returncode == 0


class App:
    def __init__(self, term=None):
        self.t = term or Terminal()
        self.facts, self.secrets, self.transcript = {}, {}, []
        self.agent = None

    # Wake

    def welcome(self):
        self.t.message("Imagine it. Then boot it.",
                       "This little system will ask about the computer you have always wanted, then build it for you."
                       "\n\nNothing on this computer changes until you approve the final design.", "welcome", settling=5)
        if not hardware.is_uefi():
            self.t.message("This computer started in legacy BIOS mode",
                           "Figment needs UEFI. Turn on UEFI boot in the firmware settings, then start again.",
                           prompt="Press Enter to restart")
            self.reboot()

    def keyboard(self):
        pick = self.t.choose("Which keyboard and language?", [k[0] for k in KEYMAPS], "wake", other=True, back=False,
                             note="You can also type a Linux keymap name, such as us or colemak.")
        if isinstance(pick, int):
            _, keymap, locale = KEYMAPS[pick]
        else:
            keymap, locale = pick, "en_US.UTF-8"
        if subprocess.run(["loadkeys", keymap], capture_output=True).returncode and not isinstance(pick, int):
            self.t.message("That keymap was not found", "Please choose again.")
            return self.keyboard()
        self.facts.update(keymap=keymap, locale=locale)

    def timezone(self):
        root = Path("/usr/share/zoneinfo")
        regions = ["Africa", "America", "Asia", "Atlantic", "Australia", "Europe", "Indian", "Pacific"]
        while True:
            region = self.t.choose("Where are you?", [*regions, "Use UTC"], "wake", back=False)
            if region == len(regions):
                zone = "UTC"
                break
            base = root / regions[region]
            cities = sorted(str(p.relative_to(base)) for p in base.rglob("*") if p.is_file())
            city = self.t.choose("Nearest city?", [c.replace("_", " ") for c in cities], "wake")
            if city is not BACK:
                zone = f"{regions[region]}/{cities[city]}"
                break
        self.facts["timezone"] = zone
        subprocess.run(["timedatectl", "set-timezone", zone], capture_output=True)

    def network(self):
        while not self.t.busy("Looking for the internet...", online, "wake"):
            out = subprocess.run(["nmcli", "-t", "-f", "SSID,SIGNAL", "device", "wifi", "list", "--rescan", "yes"],
                                 capture_output=True, text=True).stdout
            names = list(dict.fromkeys(line.rsplit(":", 1)[0].replace("\\:", ":") for line in out.splitlines()
                                       if line.rsplit(":", 1)[0]))
            pick = self.t.choose("Choose your Wi-Fi", [*names, "Try again (or plug in a cable)"], "wake", back=False)
            if pick == len(names):
                continue
            password = self.t.ask(f"Password for {names[pick]}", "wake", "Leave with Esc if it has none.", secret=True)
            args = ["nmcli", "--wait", "30", "device", "wifi", "connect", names[pick]]
            if password is not BACK:
                args += ["password", password]
            r = self.t.busy("Connecting...", lambda: subprocess.run(args, capture_output=True, text=True), "wake")
            if r.returncode:
                self.t.message("That did not connect", (r.stderr or r.stdout).strip()[-300:], "wake")

    # Choose a mind

    def choose_agent(self):
        if cmdline("agent") in ("pretend", "relay"):
            from .pretend import Pretend, Relay
            self.agent = Pretend() if cmdline("agent") == "pretend" else Relay()
            return
        kinds = list(ALL.values())
        while True:
            pick = self.t.choose("Which AI should build it with you?", [k.name for k in kinds], "choose a mind",
                                 "You need your own account. A build uses some of your plan or API credit.", back=False)
            agent = kinds[pick]()
            try:
                self.t.busy(f"Installing {agent.name}...", lambda: subprocess.run(
                    agent.install_command(), check=True, capture_output=True, text=True), "choose a mind")
            except subprocess.CalledProcessError as e:
                self.t.message(f"{agent.name} did not install", (e.stderr or "")[-400:], "choose a mind")
                continue
            if self.sign_in(agent):
                self.agent = agent
                return

    def sign_in(self, agent):
        ways = (["Sign in with my account"] if agent.login_command else []) + ["Paste an API key"]
        pick = self.t.choose(f"Connect {agent.name}", ways, "choose a mind")
        if pick is BACK:
            return False
        if ways[pick].startswith("Sign"):
            self.t.header("choose a mind")
            self.t.write(f"  {agent.login_note}\n\n\033[?25h")
            login_with_qr(agent)
        else:
            key = self.t.ask(f"{agent.name} API key", "choose a mind", "Kept in memory only.", secret=True)
            if key is BACK:
                return False
            agent.use_key(key)
        try:
            self.t.busy(f"Saying hello to {agent.name}...", lambda: agent.ask(
                'Reply with exactly this JSON: {"ok": true}', lambda v: v), "choose a mind")
            return True
        except AgentError as e:
            self.t.message(f"{agent.name} is not ready", str(e), "choose a mind")
            return False

    # Choose a place

    def place(self):
        gb = 10**9
        while True:
            found = hardware.disks(hardware.live_disk())
            if not found:
                self.t.message("No suitable disk found", "Figment needs a disk of at least 20 GB. Connect one, "
                               "then press Enter.", "choose a place")
                continue
            choices = []
            for d in found:
                free = disks.largest_free(d["path"])
                name = f"{d['model']} ({d['size'] // gb} GB, {d['path']})"
                keep = "Windows" if d["windows"] else "what is there now"
                if d["has_data"] and free >= 20 * gb:
                    choices.append((f"Keep {keep}, use {free // gb} GB of free space on {name}", d, False))
                elif d["has_data"]:
                    choices.append((f"Keep {keep} on {name}: show me how to make room", d, None))
                choices.append((f"Use all of {name}" + (f", ERASING {'Windows and everything' if d['windows'] else 'what is'} on it" if d["has_data"] else ""), d, True))
            pick = self.t.choose("Where should your OS live?", [c[0] for c in choices], "choose a place",
                                 "Nothing is written yet.", back=False)
            _, disk, erase = choices[pick]
            if erase is None:
                self.t.message("Make some room first", ROOM_WINDOWS if disk["windows"] else ROOM_OTHER, "choose a place",
                               "Press Enter to go back")
                continue
            if not erase and disk["bitlocker"]:
                self.t.message("Save your BitLocker key first", BITLOCKER, "choose a place")
            lock = self.t.choose("Encrypt the disk?", ["Yes, ask for a passphrase at every start", "No"],
                                 "choose a place", "Encryption protects your files if the computer is lost or stolen.")
            if lock is BACK:
                continue
            if lock == 0:
                phrase = self.t.new_secret("Choose a disk passphrase", "choose a place",
                                           "If you forget it, your files cannot be recovered.", 8)
                if phrase is BACK:
                    continue
                self.secrets["disk"] = phrase
            else:
                self.secrets.pop("disk", None)
            self.facts.update(disk=disk["path"], disk_label=disk["model"], disk_size=disk["size"], erase=erase,
                              has_data=disk["has_data"])
            return

    def person(self):
        while True:
            user = self.t.ask("Pick a username", "you", "Small letters and numbers, starting with a letter.")
            if user is not BACK and re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", user) and not subprocess.run(
                    ["getent", "passwd", user], capture_output=True).stdout:
                break
        password = BACK
        while password is BACK:
            password = self.t.new_secret(f"Choose a password for {user}", "you")
        self.facts["user"], self.secrets["user"] = user, password

    # Dream

    def interview(self):
        plan_cards = hardware.gpus()
        self.facts.update(gpus=[g.label for g in plan_cards], memory_gb=hardware.memory_gb(),
                          laptop=hardware.is_laptop())
        while True:
            covered = {t["topic"] for t in self.transcript}
            remaining = [k for k in TOPICS if k not in covered]
            q = self.think("Thinking of a good question...", lambda: self.agent.ask(
                prompts.interview(self.transcript, self.facts, remaining, len(self.transcript)),
                lambda v: check_question(v, remaining)))
            if q["type"] == "done":
                extra = self.t.ask("Anything else you want?", "dream", "Anything the questions missed, big or small. "
                                   "Type it in your own words, or just press Enter to carry on.", optional=True)
                if extra is BACK:
                    self.transcript.pop()
                    continue
                self.facts["wishes"] = extra.strip()
                self.facts["wallpaper_3d"] = hardware.can_render() and self.t.choose(
                    "May your AI model your wallpaper in 3D?", ["Yes, make one just for me", "No, use a real photograph"],
                    "dream", "This computer is fast enough. It adds about 10 to 30 minutes and downloads Blender, "
                    "which is removed afterwards.", back=False) == 0
                if extra.strip():
                    self.transcript.append({"topic": "extra", "text": "Anything else you want?", "answer": extra.strip()})
                return
            step = f"dream  {len(covered)}/{len(TOPICS)}"
            answer = self.t.choose(q["text"], q["options"], step, other=True, surprise=True,
                                   back=bool(self.transcript))
            if answer is BACK:
                self.transcript.pop()
                continue
            if answer is SURPRISE:
                answer = "Surprise me"
            elif isinstance(answer, int):
                answer = q["options"][answer]
            self.transcript.append({"topic": q["topic"], "text": q["text"], "answer": answer})

    def think(self, label, work):
        """Network hiccups and usage limits should not lose the interview."""
        while True:
            try:
                return self.t.busy(label, work, "dream")
            except AgentError as e:
                self.t.message(f"{self.agent.name} hit a problem", str(e), "dream",
                               "Your answers are safe. Press Enter to try again")

    def blueprint(self):
        b = self.think("Drawing up your blueprint...", lambda: self.agent.ask(
            prompts.blueprint(self.transcript, self.facts), check_blueprint))
        while True:
            self.t.pager(self.blueprint_lines(b), "blueprint", "Up/Down to scroll, Enter for choices")
            pick = self.t.choose(f"Is this {b['name']}?", ["Yes, build it", "Change something", "Read it again"],
                                 "blueprint", back=False)
            if pick == 1:
                change = self.t.ask("What should change?", "blueprint")
                if change is not BACK:
                    b = self.think("Redrawing...", lambda: self.agent.ask(
                        prompts.blueprint(self.transcript, self.facts, b, change), check_blueprint))
            elif pick == 0 and self.confirm(b):
                return b

    def blueprint_lines(self, b):
        out = [f"  {BOLD}{ACCENT}{b['name']}{RESET}  {DIM}{b['tagline']}{RESET}", "",
               "  " + " ".join(colour_block(c, 8) for c in b["palette"]), ""]
        out += self.t.wrap(b["summary"]) + [""]
        for label, key in (("Desktop", "desktop"), ("Look", "look"), ("Input", "input"), ("Privacy", "privacy"),
                           ("Upkeep", "upkeep"), ("Extras", "extras")):
            out += [f"  {BOLD}{label}{RESET}", *self.t.wrap(b[key], "    ")]
        out += [f"  {BOLD}Apps{RESET}", *(line for a in b["apps"] for line in self.t.wrap(a, "    "))]
        graphics = ", ".join(self.facts["gpus"]) or "generic"
        where = "whole disk, erased" if self.facts["erase"] else "free space only"
        out += [f"  {BOLD}Computer{RESET}", f"    Graphics drivers: {graphics}",
                f"    Disk: {self.facts['disk_label']} {self.facts['disk']} ({where}"
                + (", encrypted)" if "disk" in self.secrets else ")")]
        return out

    def confirm(self, b):
        if self.agent.credentials or self.agent.secret_env:
            keep = self.t.choose(f"Keep {self.agent.name} signed in on your new OS?",
                                 ["Yes, so the helper works straight away", "No, I will sign in again"], "blueprint",
                                 "Only the administrator account on that computer can read it.")
            if keep is BACK:
                return False
            self.facts["keep_login"] = keep == 0
        if self.facts["erase"]:
            name = os.path.basename(self.facts["disk"])
            warning = "Everything on this disk will be gone for good." if self.facts["has_data"] else \
                "This disk looks empty. It will be set up from scratch."
            typed = self.t.ask(f"Type {name} to begin", "blueprint",
                               f"{self.facts['disk_label']}, {self.facts['disk_size'] // 10**9} GB. {warning}")
            return typed == name
        return self.t.choose("Ready?", ["Begin"], "blueprint", "Only the free space will be used.") == 0

    # Build

    def build(self, b, layout=None, done=0, made=None, screen=None):
        plan = hardware.driver_plan(hardware.gpus())
        self.facts.update(needs_32bit=b["needs_32bit"], early_kms=plan.early_kms,
                          hostname=re.sub(r"[^a-z0-9]+", "-", b["name"].lower()).strip("-") or "figment",
                          drivers={"packages": plan.packages, "packages_32bit": plan.packages_32bit,
                                   "notes": plan.notes})
        if cmdline("serial"):
            self.facts["kernel_extra"] = " console=tty0 console=ttyS0"
        screen = BuildScreen(self.t, b["name"], MILESTONES)
        builder = Builder(b, self.facts, self.agent, screen, self.secrets, layout, done)
        builder.made = made or builder.made
        while True:
            try:
                leftovers = screen.run(builder.build)
                break
            except Exception as e:
                Path("/run/figment-build.log").write_text("\n".join(screen.log))
                pick = self.t.choose(f"{MILESTONES[min(builder.done, len(MILESTONES) - 1)]} hit a problem",
                                     ["Try that part again", "Read the log", "Open a command line"], "build",
                                     str(e)[-500:], back=False)
                if pick == 1:
                    self.t.pager(["  " + x for x in screen.log[-500:]], "log")
                elif pick == 2:
                    self.t.write("\033[2J\033[H\033[?25hType exit to come back.\n")
                    subprocess.run(["bash"])
                if builder.done == 0:
                    disks.unmount()
        self.finish(b, leftovers, screen)

    def finish(self, b, leftovers, screen):
        log = Path("/mnt/var/log/figment-build.log")
        log.write_text("\n".join(screen.log))
        log.chmod(0o600)
        body = "Remove the USB stick when the screen goes dark.\n\nYour helper is built in. Run figment in any terminal " \
               "to ask your AI to change or fix anything, with full access to the system."
        if leftovers:
            body += "\n\nGood to know:\n" + "\n".join("- " + x.split("\n")[0] for x in leftovers)
        self.t.message(f"{b['name']} is ready to meet you", body, "done", "Press Enter to restart")
        disks.unmount()
        self.reboot()

    def reboot(self):
        subprocess.run(["systemctl", "reboot"])
        time.sleep(60)

    def try_resume(self):
        """Offer to carry on after a power cut or crash."""
        left = disks.unfinished()
        if not left:
            return False
        efi, root, locked = left
        try:
            phrase = None
            if locked:
                if self.t.choose("There may be an unfinished build here", ["Unlock it and look", "Start fresh"],
                                 back=False) == 1:
                    return False
                phrase = self.t.ask("Disk passphrase", secret=True)
                if phrase is BACK:
                    return False
            layout = disks.reopen(efi, root, phrase)
            state = json.loads(Path("/mnt", STATE).read_text())
            # Before the account exists there is too little to be worth keeping.
            if 4 <= state["done"] < state["total"] and self.t.choose(
                    f"Carry on building {state['blueprint']['name']}?",
                    [f"Yes, {state['done']} of {state['total']} parts are done", "No, start fresh"], back=False) == 0:
                self.facts = state["facts"]
                self.choose_agent()
                self.build(state["blueprint"], layout, state["done"], state.get("made"))
                return True
        except (OSError, ValueError, KeyError, disks.DiskError):
            pass
        disks.unmount()
        return False

    def run(self):
        self.welcome()
        self.keyboard()
        self.network()
        if self.try_resume():
            return
        self.timezone()
        self.choose_agent()
        self.place()
        self.person()
        self.interview()
        self.build(self.blueprint())


def show_qr():
    try:
        height = int(Path("/sys/class/graphics/fb0/virtual_size").read_text().split(",")[1])
    except (OSError, ValueError):
        return
    show_picture(QR, corner=height * 45 // 100)


def login_with_qr(agent):
    """Run the CLI's own login and draw a QR code for any link it prints."""
    seen, buffer = set(), bytearray()

    def read(fd):
        data = os.read(fd, 4096)
        buffer.extend(data)
        text = re.sub(rb"\033\[[0-9;?]*[a-zA-Z]", b"", bytes(buffer)).decode(errors="ignore")
        for url in re.findall(r"https://\S+(?=\s)", text):
            if url not in seen:
                seen.add(url)
                made = subprocess.run(["qrencode", "-l", "L", "-m", "3", "-s", "8", "-o", QR, url], capture_output=True)
                if made.returncode == 0:
                    data += b"\r\nOr scan the square on the right with your phone.\r\n"
                    # Drawn as a picture just after this text, because console fonts lack the block characters.
                    threading.Timer(0.5, show_qr).start()
        return data
    old = dict(os.environ)
    Path(SETUP_HOME).mkdir(parents=True, exist_ok=True, mode=0o700)
    os.environ.update(agent.env(), BROWSER="/bin/true", COLUMNS="2000")
    try:
        pty.spawn(sandbox(agent.login_command), read)
    finally:
        os.environ.clear()
        os.environ.update(old)


def main():
    load_font()
    try:
        App().run()
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(RESET + "\033[?25h\n")


if __name__ == "__main__":
    main()
