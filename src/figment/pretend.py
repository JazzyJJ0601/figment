"""A scripted stand-in for an AI, used to test Figment without an account."""
import json
import time
import urllib.request

from .agents import Agent, Claude
from .blueprint import TOPICS

QUESTIONS = {
    "you": ("What will you mostly do on this computer?", ["Play games", "Write and study", "Make music or art", "A bit of all"]),
    "feel": ("Close your eyes and turn it on. How does it feel?", ["Calm, like midnight", "Bright and crisp", "Loud and neon"]),
    "desktop": ("How should windows behave?", ["Snap into place by themselves", "Float where I put them"]),
    "input": ("What do your hands like?", ["Keyboard for everything", "Mouse first", "Half and half"]),
    "apps": ("Which apps do you want on day one?", ["Just a browser", "Browser and text editor", "The works"]),
    "hardware": ("Anything you plug in?", ["Headphones", "A printer", "Nothing special"]),
    "privacy": ("How careful should it be?", ["Sensible defaults", "Very private"]),
    "upkeep": ("Who looks after updates?", ["Remind me", "I will do it"]),
    "identity": ("What should your OS be called?", ["Nightjar", "Ember", "Saltwater"]),
}

BLUEPRINT = {
    "name": "Nightjar", "tagline": "Quiet, quick and dark", "summary": "A calm tiling desktop that stays out of the way.",
    "desktop": "Sway, windows tile by themselves, one slim bar", "look": "Midnight blue with amber highlights",
    "palette": ["#0f1626", "#1f2d3d", "#5b8c7b", "#e0a458", "#f2ead8"], "input": "Keyboard first, Super key shortcuts",
    "apps": ["Foot: terminal"], "privacy": "Firewall on", "upkeep": "Reminders only", "extras": "None",
    "needs_32bit": False, "firewall": True, "bluetooth": False, "printing": False}

SWAY = """set $mod Mod4
output * bg #0f1626 solid_color
client.focused #e0a458 #1f2d3d #f2ead8 #e0a458 #e0a458
default_border pixel 3
gaps inner 12
bar {
    position top
    status_command while date +'%a %d %b  %H:%M'; do sleep 20; done
    colors {
        background #1f2d3d
        statusline #f2ead8
        focused_workspace #e0a458 #e0a458 #0f1626
    }
}
bindsym $mod+Return exec foot
bindsym $mod+F1 exec foot figment
bindsym $mod+d exec fuzzel
bindsym $mod+q kill
bindsym $mod+Shift+e exit
exec foot
"""


class Pretend(Agent):
    key, name, command = "pretend", "Pretend AI", "true"

    def __init__(self):
        super().__init__()
        self.broke_once = False

    def install_command(self):
        return ["true"]

    def reply(self, prompt, pictures=()):
        time.sleep(0.4)
        if "You interview them" in prompt:
            left = prompt.rsplit("Topics still uncovered: ", 1)[1].split("\n")[0].split(", ")
            if left[0] not in TOPICS:
                return '{"type":"done"}'
            text, options = QUESTIONS[left[0]]
            return "Sure!\n```json\n" + json.dumps(
                {"type": "question", "topic": left[0], "text": text, "options": options}) + "\n```"
        if "finished design" in prompt:
            return json.dumps(BLUEPRINT)
        user = prompt.split("Username: ", 1)[1].split("\n")[0]
        if "the DESKTOP" in prompt:
            if not self.broke_once:
                # Proves that a bad plan is undone and corrected.
                self.broke_once = True
                return json.dumps({"summary": "A first try", "packages": ["figment-no-such-package"]})
            return json.dumps({
                "summary": "Sway desktop with a slim bar",
                "packages": ["sway", "swaybg", "foot", "fuzzel", "greetd", "greetd-tuigreet", "polkit"],
                "files": [{"path": f"/home/{user}/.config/sway/config", "content": SWAY},
                          {"path": "/etc/greetd/config.toml", "content":
                           '[terminal]\nvt = 1\n[default_session]\ncommand = "tuigreet --time --remember --cmd sway"\n'
                           'user = "greeter"\n'}],
                "services": ["greetd"],
                "peek": {"title": "your desktop", "lines": ["+--------------+--------------+", "|              |   music      |",
                                                              "|   browser    +--------------+", "|              |   terminal   |",
                                                              "+--------------+--------------+"]},
                "preview": {"kind": "wlroots", "command": "sway"}})
        if "LOOK AND FEEL" in prompt:
            return json.dumps({
                "summary": "Midnight and amber everywhere",
                "files": [{"path": f"/home/{user}/.config/foot/foot.ini", "content":
                           "font=monospace:size=12\npad=14x14\n[colors-dark]\nbackground=0f1626\nforeground=f2ead8\n"}],
                "peek": {"title": "your colours", "lines": ["midnight, moss, amber, bone"]},
                "preview": {"kind": "wlroots", "command": "sway"}})
        return json.dumps({"summary": "Your apps are in", "packages": ["htop"],
                           "peek": {"title": "your apps", "lines": ["Foot, a fast terminal", "htop, to see what is running"]}})


class Relay(Claude):
    """Real Claude for test VMs: asks tools/relay on the host, so no login enters the VM."""

    def _run(self, args, prompt, timeout=1500):
        request = urllib.request.Request("http://10.0.2.2:8018/", prompt.encode())
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.read().decode()
