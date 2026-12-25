"""One small adapter per AI CLI. During setup they only answer; they get no tools."""
import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .blueprint import Invalid, extract_json

CLI_DIR = "/opt/figment/cli"
# During setup each CLI lives here, with this as its only writable folder.
SETUP_HOME = "/var/lib/figment/agent"
VISIBLE_ETC = ("ssl", "ca-certificates", "resolv.conf", "hosts", "nsswitch.conf", "passwd", "group", "localtime")


def sandbox(args, home=SETUP_HOME):
    """Network, its own folder and read-only programs. No disks or passwords."""
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64", "--dev", "/dev", "--proc", "/proc",
           "--tmpfs", "/tmp", "--tmpfs", "/run", "--ro-bind-try", CLI_DIR, CLI_DIR, "--bind", home, "/root"]
    for name in VISIBLE_ETC:
        cmd += ["--ro-bind-try", os.path.realpath(f"/etc/{name}"), f"/etc/{name}"]
    return cmd + ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--die-with-parent", "--cap-drop", "ALL",
                  "--chdir", "/root", *args]


class AgentError(RuntimeError):
    pass


class Agent:
    key = name = package = command = env_key = ""
    login_command = None      # None means API key only
    login_note = ""
    can_see = False           # accepts pictures
    credentials = ()          # paths under $HOME, copied to the new OS only with consent

    def __init__(self):
        self.secret_env = {}

    def env(self):
        return {**os.environ, "PATH": f"{CLI_DIR}/bin:" + os.environ.get("PATH", "/usr/bin"),
                "HOME": "/root", "NO_COLOR": "1", **self.secret_env}

    def install_command(self):
        # npm 12 skips a package's own setup unless it is named here. Running it once proves that it works.
        return ["sh", "-ec", f"npm install --global --no-fund --no-audit --allow-scripts={self.package} "
                f"--prefix {CLI_DIR} {self.package}; {CLI_DIR}/bin/{self.command} --version"]

    def use_key(self, key):
        self.secret_env = {self.env_key: key.strip()}

    def _run(self, args, prompt, timeout=900):
        Path(SETUP_HOME).mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            r = subprocess.run(sandbox(args), input=prompt, capture_output=True, text=True, timeout=timeout,
                               env=self.env())
        except subprocess.TimeoutExpired:
            raise AgentError(f"{self.name} took too long to answer.")
        except FileNotFoundError:
            raise AgentError(f"{self.name} is not installed.")
        if r.returncode:
            raise AgentError(self.redact((r.stderr or r.stdout).strip()[-600:]) or f"{self.name} stopped unexpectedly.")
        return r.stdout

    def redact(self, text):
        for value in self.secret_env.values():
            text = text.replace(value, "[hidden]")
        return re.sub(r"\b(sk-[\w-]{12,}|AIza[\w-]{20,})", "[hidden]", text)

    def reply(self, prompt, pictures=()):
        raise NotImplementedError

    def ask(self, prompt, check, attempts=3, pictures=()):
        """Ask for JSON and hand validation errors back until it is usable."""
        problem = ""
        for _ in range(attempts):
            text = self.reply(prompt + problem, pictures)
            try:
                return check(extract_json(text))
            except Invalid as e:
                problem = f"\n\nYour previous reply was rejected: {e}\nReply again with one corrected JSON object only."
        raise AgentError(f"{self.name} could not produce a usable answer. Last problem: {e_text(problem)}")


def e_text(problem):
    return problem.split("rejected: ", 1)[-1].split("\n", 1)[0]


def media_type(path):
    return "image/jpeg" if str(path).endswith(".jpg") else "image/png"


class Claude(Agent):
    key, name, command = "claude", "Claude", "claude"
    package, env_key = "@anthropic-ai/claude-code", "ANTHROPIC_API_KEY"
    login_command = ["claude", "auth", "login"]
    login_note = "After approving on your phone, type the code it gives you here."
    credentials = (".claude/.credentials.json",)
    can_see = True
    model = "claude-opus-5-6"
    args = ["claude", "-p", "--model", model, "--fallback-model", "opus,sonnet", "--tools", "", "--strict-mcp-config",
            "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]

    def reply(self, prompt, pictures=()):
        content = [{"type": "image", "source": {"type": "base64", "media_type": media_type(p),
                                                "data": base64.b64encode(Path(p).read_bytes()).decode()}}
                   for p in pictures] + [{"type": "text", "text": prompt}]
        out = self._run(self.args, json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n")
        data = None
        for line in out.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                data = event
        if data is None:
            raise AgentError("Claude returned something unreadable.")
        if data.get("is_error"):
            raise AgentError(self.redact(str(data.get("result", "Claude reported an error."))[:600]))
        return data.get("result", "")


class Codex(Agent):
    key, name, command = "codex", "ChatGPT", "codex"
    package, env_key = "@openai/codex", "CODEX_API_KEY"
    login_command = ["codex", "login", "--device-auth"]
    login_note = "If it is refused, turn on device code login in ChatGPT's security settings."
    credentials = (".codex/auth.json",)
    can_see = True

    def reply(self, prompt, pictures=()):
        # The sandbox only shows Codex its own folder, so pictures are copied there.
        images = []
        for p in pictures:
            shutil.copy(p, SETUP_HOME)
            images += ["--image", f"/root/{Path(p).name}"]
        # Only the final message goes to stdout; progress goes to stderr.
        return self._run(["codex", "exec", *images, "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
                          "--color", "never", "-"], prompt)


class Antigravity(Agent):
    key, name, command = "antigravity", "Antigravity (Google)", "agy"
    package, env_key = "antigravity", "GEMINI_API_KEY"
    login_command = ["agy", "login", "--no-browser"]
    login_note = "After approving on your phone, type the code it gives you here."
    credentials = (".gemini",)

    def install_command(self):
        # Google's installer checks the download against a published SHA-512.
        return ["bash", "-c", "set -o pipefail; curl -fsSL https://antigravity.google/cli/install.sh | "
                f"bash -s -- --dir {CLI_DIR}/bin && {CLI_DIR}/bin/{self.command} --version"]

    def reply(self, prompt, pictures=()):
        settings = {"toolPermission": "strict"}
        if self.secret_env:
            settings["modelProvider"] = "gemini"
        out = self._run(["agy", "--no-server", "--disable-slash-commands", "--mode", "plan", "--settings",
                         json.dumps(settings), "--output-format", "json", "-p", prompt], "")
        try:
            data = extract_json(out)
        except Invalid:
            raise AgentError("Antigravity returned something unreadable.")
        if data.get("error"):
            raise AgentError(self.redact(str(data["error"])[:600]))
        return data.get("response", "")


ALL = {a.key: a for a in (Claude, Codex, Antigravity)}
