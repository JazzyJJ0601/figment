"""Drive a test VM through QEMU's control socket: press keys, take screenshots."""
import json
import socket
import subprocess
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


if __name__ == "__main__":
    # Steps: k:ret  t:text  w:seconds  s:screenshot-name
    vm = VM()
    for step in sys.argv[1:]:
        kind, _, value = step.partition(":")
        {"k": vm.key, "t": vm.type, "w": lambda v: time.sleep(float(v)), "s": vm.shot}[kind](value)
