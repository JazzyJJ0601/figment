"""Drive a test VM through QEMU's control socket: press keys, take screenshots."""
import json
import re
import socket
import sys
import time

KEYS = {" ": "spc", "-": "minus", "/": "slash", ".": "dot", "\n": "ret", ",": "comma", ";": "semicolon", "=": "equal"}
SHIFTED = {"_": "minus", ":": "semicolon", "|": "backslash", ">": "dot", "&": "7", "!": "1", "?": "slash", '"': "apostrophe",
           "$": "4", "*": "8", "(": "9", ")": "0", "~": "grave_accent"}


class VM:
    def __init__(self, path="/figment/work/vm/qmp"):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.f = self.s.makefile("rw")
        self.f.readline()
        self.cmd("qmp_capabilities")

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "error" in r:
                raise RuntimeError(r["error"]["desc"])
            if "return" in r:
                return r["return"]

    def key(self, combo):
        self.cmd("send-key", keys=[{"type": "qcode", "data": k} for k in combo.split("+")], **{"hold-time": 30})
        time.sleep(0.07)

    def type(self, text):
        for c in text:
            self.key("shift+" + c.lower() if c.isupper() else "shift+" + SHIFTED[c] if c in SHIFTED else KEYS.get(c, c))

    def shot(self, name):
        self.cmd("screendump", filename=f"/figment/work/vm/{name}.png", format="png")


class Serial:
    """A root shell on the VM's serial line."""

    def __init__(self, user="root", password=None, path="/figment/work/vm/tty"):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.s.settimeout(1)
        self.s.sendall(b"\x03\r")
        if "login:" in self.until("login:", "# ", "$ ", limit=6):
            self.s.sendall(user.encode() + b"\r")
            if password:
                self.until("assword:")
                self.s.sendall(password.encode() + b"\r")
            self.until("# ", "$ ")
        self.s.sendall(b"exec env TERM=dumb bash --norc --noprofile\r")
        time.sleep(0.4)
        self.s.sendall(b"stty -echo; PS1=; PS0=; PROMPT_COMMAND=; echo rea''dy\r")
        self.until("ready")

    def until(self, *marks, limit=15):
        data, end = "", time.time() + limit
        while time.time() < end and not any(m in data for m in marks):
            try:
                data += self.s.recv(65536).decode(errors="ignore")
            except TimeoutError:
                pass
        return data

    def run(self, command, wait=120):
        self.s.sendall(command.encode() + b"\necho do''ne-$?.\n")
        out = ""
        end = time.time() + wait
        while not re.search(r"done-\d+\.", out) and time.time() < end:
            out += self.until("done-", limit=2)
        return out.replace("\r", "").strip()

    def screen(self):
        """Text now on the VM's first console."""
        return self.run("fold -w $(stty -F /dev/tty1 size | cut -d' ' -f2) /dev/vcs1 | sed 's/ *$//' | grep .")


def expect(serial, text, limit=60):
    end, seen = time.time() + limit, ""
    while time.time() < end:
        seen = serial.screen()
        if text in seen:
            return
        time.sleep(0.3)
    sys.exit(f"Never saw {text!r}. Screen:\n{seen}")


if __name__ == "__main__":
    # Steps: k:ret  t:text  w:seconds  s:screenshot-name  e:text-to-wait-for
    # or: x "shell command"
    if sys.argv[1] == "x":
        sys.exit(print(Serial().run(*sys.argv[2:])))
    vm = VM()
    line = Serial() if any(a.startswith("e:") for a in sys.argv) else None
    steps = {"k": vm.key, "t": vm.type, "w": lambda v: time.sleep(float(v)), "s": vm.shot,
             "e": lambda v: expect(line, v)}
    for step in sys.argv[1:]:
        kind, _, value = step.partition(":")
        steps[kind](value)
