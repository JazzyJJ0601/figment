"""The approved design, and the checks applied to anything an AI returns."""
import json
import posixpath
import re

TOPICS = {
    "you": "what the computer is for and how comfortable they are with Linux",
    "feel": "mood, colours, light or dark, calm or flashy, computers they loved before",
    "desktop": "floating or tiling windows, panels, launcher, animations",
    "input": "shortcuts, mouse or keyboard first, touchpad",
    "apps": "browser, games, coding, music, art, office: what they actually use",
    "hardware": "screens, printers, Bluetooth, controllers, anything unusual",
    "privacy": "login style, firewall, how private they want to be",
    "upkeep": "update style, backups, how much the AI may do later",
    "identity": "the name of their OS, wallpaper and boot style",
}
FIELDS = {"name": str, "tagline": str, "summary": str, "desktop": str, "look": str, "palette": list,
          "input": str, "apps": list, "privacy": str, "upkeep": str, "extras": str,
          "needs_32bit": bool, "firewall": bool, "bluetooth": bool, "printing": bool}

HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
PACKAGE = re.compile(r"[a-z0-9@_+][a-z0-9@._+-]*\Z")
UNIT = re.compile(r"[A-Za-z0-9@._\\-]+\Z")
# Owned by Figment's tested code. A plan that touches these is sent back.
PROTECTED = ("/boot", "/efi", "/dev", "/proc", "/sys", "/run", "/tmp", "/etc/fstab", "/etc/crypttab", "/etc/passwd",
             "/etc/shadow", "/etc/group", "/etc/gshadow", "/etc/sudoers", "/etc/sudoers.d", "/etc/mkinitcpio.conf",
             "/etc/mkinitcpio.conf.d", "/etc/pacman.conf", "/etc/pacman.d", "/etc/pam.d", "/usr/lib/figment",
             "/usr/local/bin/figment", "/var/lib/figment", "/var/lib/pacman")


class Invalid(ValueError):
    pass


def extract_json(text):
    """Accept a bare object, or one wrapped in prose or a code fence."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text or ""):
        try:
            value, _ = decoder.raw_decode(text[match.start():])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    raise Invalid("The reply did not contain a JSON object.")


def printable(text, limit=2000):
    """Strip control characters, so AI text cannot drive the terminal."""
    return "".join(c for c in str(text) if c == "\n" or c.isprintable())[:limit]


def check_question(q, remaining):
    if q.get("type") == "done":
        if remaining:
            raise Invalid("Not finished. These topics are still uncovered: " + ", ".join(remaining))
        return {"type": "done"}
    if q.get("topic") not in TOPICS:
        raise Invalid("topic must be one of: " + ", ".join(TOPICS))
    options = q.get("options")
    if not isinstance(q.get("text"), str) or not q["text"].strip():
        raise Invalid("text must be a question")
    if not isinstance(options, list) or not 2 <= len(options) <= 6 or not all(isinstance(o, str) for o in options):
        raise Invalid("options must be a list of 2 to 6 strings")
    return {"type": "question", "topic": q["topic"], "text": printable(q["text"], 400),
            "options": [printable(o, 90).replace("\n", " ") for o in options]}


def check_blueprint(b):
    clean = {}
    for name, kind in FIELDS.items():
        if not isinstance(b.get(name), kind):
            raise Invalid(f"'{name}' is missing or is not a {kind.__name__}")
        clean[name] = printable(b[name]) if kind is str else b[name]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '._-]{0,29}", clean["name"]):
        raise Invalid("'name' must be 1 to 30 letters, numbers, spaces or simple punctuation")
    if not 3 <= len(clean["palette"]) <= 8 or not all(isinstance(c, str) and HEX.match(c) for c in clean["palette"]):
        raise Invalid("'palette' must be 3 to 8 colours like #1a2b3c")
    if not all(isinstance(a, str) for a in clean["apps"]):
        raise Invalid("'apps' must be a list of strings")
    clean["apps"] = [printable(a, 160) for a in clean["apps"]]
    return clean


def to_toml(b):
    # JSON strings, booleans and string arrays are also valid TOML.
    return "# Figment blueprint. Safe to share: contains no passwords or keys.\n" + "".join(
        f"{k} = {json.dumps(b[k], ensure_ascii=True)}\n" for k in FIELDS)


def check_path(path):
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//") or "\0" in path \
            or posixpath.normpath(path) != path:
        raise Invalid(f"file path must be absolute and tidy: {path!r}")
    if path == "/" or any(path == p or path.startswith(p + "/") for p in PROTECTED):
        raise Invalid(f"{path} is managed by Figment and cannot be changed by a plan")
    return path


def check_plan(plan):
    """Validate one milestone plan. Raises Invalid with a message the AI can act on."""
    def strings(key):
        value = plan.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise Invalid(f"'{key}' must be a list of strings")
        return value

    out = {"summary": printable(plan.get("summary", ""), 200), "packages": strings("packages"),
           "commands": strings("commands"), "services": strings("services"), "files": []}
    for p in out["packages"]:
        if not PACKAGE.match(p):
            raise Invalid(f"not a package name: {p!r}")
    for s in out["services"]:
        if not UNIT.match(s) or s.startswith("-"):
            raise Invalid(f"not a service name: {s!r}")
    files = plan.get("files", [])
    if not isinstance(files, list):
        raise Invalid("'files' must be a list")
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get("content"), str):
            raise Invalid("each file needs a path and text content")
        out["files"].append({"path": check_path(f.get("path")), "content": f["content"],
                             "executable": f.get("executable") is True})
    peek = plan.get("peek") if isinstance(plan.get("peek"), dict) else {}
    lines = peek.get("lines") if isinstance(peek.get("lines"), list) else []
    out["peek"] = {"title": printable(peek.get("title", "a first look"), 50).replace("\n", " "),
                   "lines": [printable(x, 76).replace("\n", " ") for x in lines[:10]]}
    preview = plan.get("preview") if isinstance(plan.get("preview"), dict) else {}
    kind, command = preview.get("kind"), preview.get("command")
    scene = preview.get("scene") if isinstance(preview.get("scene"), str) else ""
    out["preview"] = {"kind": kind, "command": command, "scene": scene} \
        if kind in ("wlroots", "x11") and isinstance(command, str) else None
    return out


def check_review(reply):
    """None when the AI is happy with its work, otherwise a plan that improves it."""
    return None if isinstance(reply, dict) and reply.get("good") is True else check_plan(reply)
