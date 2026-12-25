"""Plain text screens that work on a bare Linux console."""
import os
import re
import select
import shutil
import subprocess
import sys
import termios
import textwrap
import threading
import time
import tty
from contextlib import contextmanager
from pathlib import Path

RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[90m"
ACCENT, GOOD, WARN = "\033[95m", "\033[92m", "\033[93m"
BACK, SURPRISE = object(), object()


# Console colours the interface does not use, free to be redefined as swatches.
SLOTS, slot_of = (31, 32, 33, 34, 35, 36, 91, 94, 96), {}


def colour_block(hex_colour, width=6):
    """A swatch in the true colour, even on a 16-colour Linux console."""
    if os.environ.get("TERM") != "linux":
        r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
        return f"\033[48;2;{r};{g};{b}m{' ' * width}{RESET}"
    if hex_colour not in slot_of:
        if len(slot_of) == len(SLOTS):
            slot_of.clear()
        slot_of[hex_colour] = SLOTS[len(slot_of)]
    code = slot_of[hex_colour]
    index = code - 30 if code < 40 else code - 82
    return f"\033]P{index:X}{hex_colour[1:]}\033[{code}m{'█' * width}{RESET}"


def visible(text):
    return len(re.sub(r"\033(\[[0-9;]*m|\]P[0-9A-Fa-f]{7})", "", text))


class Terminal:
    def size(self):
        s = shutil.get_terminal_size((80, 25))
        return max(s.columns, 40), max(s.lines, 20)

    def write(self, text):
        sys.stdout.write(text)
        sys.stdout.flush()

    def wrap(self, text, indent="  "):
        width = min(self.size()[0], 100) - 4
        return [indent + line for para in text.split("\n") for line in (textwrap.wrap(para, width) or [""])]

    def header(self, step=""):
        cols = min(self.size()[0], 100)
        self.write("\033[2J\033[H\033[?25l\n")
        pad = cols - 11 - len(step)
        self.write(f"  {BOLD}{ACCENT}FIGMENT{RESET}{' ' * max(pad, 2)}{DIM}{step}{RESET}\n")
        self.write(f"  {DIM}{'─' * (cols - 4)}{RESET}\n\n")

    @contextmanager
    def raw(self):
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            yield
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    def key(self, timeout=None):
        fd = sys.stdin.fileno()
        if not select.select([fd], [], [], timeout)[0]:
            return None
        data = os.read(fd, 1)
        if data == b"\033":
            while select.select([fd], [], [], 0.03)[0]:
                data += os.read(fd, 1)
                if len(data) > 2 and (data[-1:].isalpha() or data[-1:] == b"~"):
                    break
            return {b"\033[A": "up", b"\033[B": "down"}.get(data, "esc")
        # Finish multi-byte characters such as accents.
        need = 3 if data >= b"\xf0" else 2 if data >= b"\xe0" else 1 if data >= b"\xc0" else 0
        data += os.read(fd, need) if need else b""
        return {b"\r": "enter", b"\n": "enter", b"\x7f": "backspace", b"\b": "backspace"}.get(
            data, data.decode(errors="ignore"))

    def choose(self, title, options, step="", note="", other=False, surprise=False, back=True):
        """Return an option index, typed text, BACK or SURPRISE."""
        rows = [(o, i) for i, o in enumerate(options)]
        if surprise:
            rows.append(("Surprise me", SURPRISE))
        if back:
            rows.append(("Go back", BACK))
        at, typed, top = 0, "", 0
        with self.raw():
            while True:
                self.header(step)
                head = self.wrap(title)
                self.write(BOLD + "\n".join(head) + RESET + "\n")
                notes = self.wrap(note) if note else []
                self.write(DIM + "\n".join(notes) + RESET + "\n" + ("\n" if notes else ""))
                room = max(self.size()[1] - len(head) - len(notes) - 11, 5)
                top = min(max(top, at - room + 1), at)
                for n, (label, _) in enumerate(rows[top:top + room], top):
                    number = f"{n + 1}" if n < 9 else " "
                    label = label[:self.size()[0] - 10]
                    self.write(f"  {ACCENT}>{RESET} {BOLD}{number}  {label}{RESET}\n" if n == at and not typed
                               else f"    {DIM}{number}{RESET}  {label}\n")
                if len(rows) > room:
                    self.write(f"    {DIM}   {at + 1} of {len(rows)}, keep scrolling{RESET}\n")
                if other:
                    self.write(f"\n  Or type your own: {BOLD}{typed}{RESET}_\n")
                self.write(f"\n  {DIM}Up/Down or a number, then Enter{RESET}")
                k = self.key()
                if k == "up":
                    at = (at - 1) % len(rows)
                elif k == "down":
                    at = (at + 1) % len(rows)
                elif k == "enter":
                    return typed.strip() if typed.strip() else rows[at][1]
                elif k == "backspace":
                    typed = typed[:-1]
                elif k and len(k) == 1 and k.isprintable():
                    if k.isdigit() and not typed and 0 < int(k) <= len(rows):
                        at = int(k) - 1
                    elif other:
                        typed += k
                    else:
                        # In long lists, a letter jumps to the next match.
                        order = [*range(at + 1, len(rows)), *range(at + 1)]
                        at = next((n for n in order if rows[n][0].lower().startswith(k.lower())), at)

    def ask(self, title, step="", note="", secret=False, default="", optional=False):
        typed = ""
        with self.raw():
            while True:
                self.header(step)
                self.write(BOLD + "\n".join(self.wrap(title)) + RESET + "\n")
                if note:
                    self.write(DIM + "\n".join(self.wrap(note)) + RESET + "\n")
                shown = "*" * len(typed) if secret else typed
                hint = f"  {DIM}(Enter for {default}){RESET}" if default and not typed else ""
                self.write(f"\n  > {BOLD}{shown}{RESET}_{hint}\n")
                k = self.key()
                if k == "enter" and (typed or default or optional):
                    return typed or default
                if k == "backspace":
                    typed = typed[:-1]
                elif k == "esc":
                    return BACK
                elif k and len(k) == 1 and k.isprintable():
                    typed += k

    def new_secret(self, title, step="", note="", minimum=6):
        problem = ""
        while True:
            first = self.ask(title, step, (problem + "\n" if problem else "") + note, secret=True)
            if first is BACK:
                return BACK
            if len(first) < minimum:
                problem = f"Please use at least {minimum} characters."
                continue
            if self.ask("Type it once more", step, secret=True) == first:
                return first
            problem = "Those did not match. Try again."

    def message(self, title, body="", step="", prompt="Press Enter to continue", settling=0):
        """settling: how many times to redraw while the screen is still starting up."""
        self.header(step)
        self.write(BOLD + "\n".join(self.wrap(title)) + RESET + "\n\n" + "\n".join(self.wrap(body)) + "\n")
        if prompt:
            self.write(f"\n  {DIM}{prompt}{RESET}")
            with self.raw():
                while (k := self.key(1.5 if settling else None)) != "enter":
                    if k is None and settling:
                        load_font()
                        return self.message(title, body, step, prompt, settling - 1)

    def busy(self, label, work, step=""):
        """Run work() behind a spinner. Exceptions pass through."""
        box = {}

        def run():
            try:
                box["value"] = work()
            except BaseException as e:
                box["error"] = e
        thread = threading.Thread(target=run, daemon=True)
        self.header(step)
        thread.start()
        n = 0
        while thread.is_alive():
            self.write(f"\r  {ACCENT}{'|/-' [n % 3]}{RESET} {label}")
            n += 1
            thread.join(0.15)
        self.write("\n")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def pager(self, lines, step="", footer="Up/Down to scroll, Enter to go back"):
        top = 0
        with self.raw():
            while True:
                self.header(step)
                room = self.size()[1] - 8
                self.write("\n".join(lines[top:top + room]) + f"\n\n  {DIM}{footer}{RESET}")
                k = self.key()
                if k in ("enter", "esc"):
                    return
                top = max(0, min(top + {"up": -1, "down": 1, " ": room}.get(k, 0), max(len(lines) - room, 0)))


def load_font():
    """Terminus has every character the screens use; pick a readable size."""
    # The graphics driver resets the font when it starts, so let it finish first.
    subprocess.run(["udevadm", "settle", "--timeout=10"], capture_output=True)
    try:
        width = int(Path("/sys/class/graphics/fb0/virtual_size").read_text().split(",")[0])
    except (OSError, ValueError):
        width = 0
    size = 32 if width >= 3000 else 24 if width >= 1900 else 16
    subprocess.run(["setfont", f"ter-v{size}b"], capture_output=True)


def show_picture(path, fb="fb0", corner=0):
    """Paint an image straight onto the console. False if this screen cannot.

    With corner, it becomes a square that many pixels wide at the bottom right, leaving the text beside it."""
    info = Path("/sys/class/graphics") / fb
    try:
        if not os.environ.get("TERM", "").startswith("linux") or (info / "bits_per_pixel").read_text().strip() != "32":
            return False
        width, height = map(int, (info / "virtual_size").read_text().split(","))
        stride = int((info / "stride").read_text())
        left, top = 0, 0
        if corner:
            left, top = width - corner - 16, height - corner - 16
            width = height = corner
            if left < 0 or top < 0:
                return False
        size = f"{width}x{height}"
        raw = subprocess.run(["magick", str(path), "-filter", "point" if corner else "lanczos", "-resize", size, "-background", "black", "-gravity", "center",
                              "-extent", size, "-alpha", "off", "-depth", "8", "BGRA:-"],
                             capture_output=True, check=True, timeout=30).stdout
        row = width * 4
        if len(raw) != row * height:
            return False
        with open(f"/dev/{fb}", "wb", buffering=0) as screen:
            for y in range(height):
                screen.seek((top + y) * stride + left * 4)
                screen.write(raw[y * row:(y + 1) * row])
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


class BuildScreen:
    """Milestones, current activity and sneak peeks. Runs the build in a thread."""

    def __init__(self, term, title, names):
        self.t, self.title, self.names = term, title, names
        self.done, self.now, self.detail, self.finished = 0, "Getting ready", "", []
        self.peeks, self.log, self.started = [], [], time.time()
        self.pause = threading.Event()

    def activity(self, text):
        self.now, self.detail = text, ""

    def note(self, line):
        # Show which package is being handled, so long downloads look alive.
        m = re.match(r"\s*(?:\S+\s)?(downloading|installing) (\S+?)\.\.\.$|\s*(\S+) downloading\.\.\.$", line)
        if m:
            self.detail = re.sub(r"(-[^-]+){3}$", "", m[3]) if m[3] else m[2]
        self.log = (self.log + [line])[-2000:]

    def complete(self, index, text):
        self.done = index + 1
        self.finished = (self.finished + [text])[-3:]

    def peek(self, title, lines, palette=(), picture=None):
        self.peeks.append({"title": title, "lines": lines, "palette": list(palette), "picture": picture})

    def draw(self, spin):
        total, step = len(self.names), f"{min(self.done + 1, len(self.names))} of {len(self.names)}"
        self.t.header(step)
        out = [f"  Building {BOLD}{self.title}{RESET}", ""]
        half = (total + 1) // 2
        for i in range(half):
            line = "  "
            for j in (i, i + half):
                if j < total:
                    mark = f"{GOOD}[x]{RESET}" if j < self.done else \
                        f"{ACCENT}[{'|/-'[spin % 3]}]{RESET}" if j == self.done else f"{DIM}[ ]{RESET}"
                    cell = f"{mark} {self.names[j]}"
                    line += cell + " " * max(34 - visible(cell), 1)
            out.append(line)
        minutes = int((time.time() - self.started) // 60)
        width = self.t.size()[0] - 12
        out += ["", f"  {BOLD}Now{RESET}    {self.now[:width]}{DIM}{('  ' + self.detail)[:max(width - len(self.now), 0)]}{RESET}"]
        out += [f"  {GOOD}Done{RESET}   {f[:width]}" for f in self.finished]
        if self.peeks:
            p = self.peeks[-1]
            out += ["", f"  {ACCENT}SNEAK PEEK {len(self.peeks)}{RESET}   {p['title']}"]
            if p["palette"]:
                out.append("  " + " ".join(colour_block(c) for c in p["palette"]))
            if p["picture"]:
                out.append(f"  {BOLD}A real screenshot is ready. Press P to see it.{RESET}")
            room = self.t.size()[1] - len(out) - 7
            out += ["  " + x for x in p["lines"][:max(room, 0)]]
        pause = "S resume" if self.pause.is_set() else "S pause"
        self.t.write("\n".join(out) + f"\n\n  {DIM}P peeks   L log   {pause}      {minutes} min so far{RESET}")

    def show_peeks(self):
        for n, p in reversed(list(enumerate(self.peeks, 1))):
            if p["picture"]:
                self.t.write("\033[2J\033[H")
                if show_picture(p["picture"]):
                    k = self.t.key()
                    if k in ("esc", "enter"):
                        return
                    continue
            swatch = ["  " + " ".join(colour_block(c, 10) for c in p["palette"]), ""] if p["palette"] else []
            self.t.header(f"peek {n} of {len(self.peeks)}")
            self.t.write("\n".join([f"  {BOLD}{p['title']}{RESET}", "", *swatch, *("  " + x for x in p["lines"])]))
            self.t.write(f"\n\n  {DIM}Any key for the one before, Enter to go back{RESET}")
            if self.t.key() in ("esc", "enter"):
                return

    def run(self, work):
        box = {}

        def target():
            try:
                box["value"] = work()
            except BaseException as e:
                box["error"] = e
        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        spin, last = 0, None
        with self.t.raw():
            while thread.is_alive():
                state = (self.done, self.now, self.detail, len(self.peeks), self.pause.is_set(), spin // 4)
                if state != last:
                    self.draw(spin // 4)
                    last = state
                k = (self.t.key(0.25) or "").lower()
                spin += 1
                if k == "p" and self.peeks:
                    self.show_peeks()
                    last = None
                elif k == "l":
                    self.t.pager(["  " + x for x in self.log[-500:]] or ["  Nothing yet"], "log")
                    last = None
                elif k == "s":
                    self.pause.clear() if self.pause.is_set() else self.pause.set()
        if "error" in box:
            raise box["error"]
        return box.get("value")
