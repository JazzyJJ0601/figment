"""One small adapter per AI CLI. During setup they only answer; they get no tools."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .blueprint import Invalid, extract_json

CLI_DIR = "/opt/figment/cli"
WORKDIR = "/var/lib/figment/agent"


class AgentError(RuntimeError):
    pass


class Agent:
    key = name = package = command = env_key = ""
    login_command = None      # None means API key only
    login_note = ""
    credentials = ()          # paths under $HOME, copied to the new OS only with consent

    def __init__(self):
        self.secret_env = {}

    def env(self):
        return {**os.environ, "PATH": f"{CLI_DIR}/bin:" + os.environ.get("PATH", "/usr/bin"),
                "NO_COLOR": "1", **self.secret_env}

    def install_command(self):
        return ["npm", "install", "--global", "--no-fund", "--no-audit", "--prefix", CLI_DIR, self.package]

    def use_key(self, key):
        self.secret_env = {self.env_key: key.strip()}

    def _run(self, args, prompt, timeout=900):
        Path(WORKDIR).mkdir(parents=True, exist_ok=True)
        try:
            r = subprocess.run(args, input=prompt, capture_output=True, text=True, timeout=timeout,
                               env=self.env(), cwd=WORKDIR)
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

    def reply(self, prompt):
        raise NotImplementedError

    def ask(self, prompt, check, attempts=3):
        """Ask for JSON and hand validation errors back until it is usable."""
        problem = ""
        for _ in range(attempts):
            text = self.reply(prompt + problem)
            try:
                return check(extract_json(text))
            except Invalid as e:
                problem = f"\n\nYour previous reply was rejected: {e}\nReply again with one corrected JSON object only."
        raise AgentError(f"{self.name} could not produce a usable answer. Last problem: {e_text(problem)}")


def e_text(problem):
    return problem.split("rejected: ", 1)[-1].split("\n", 1)[0]


class Claude(Agent):
    key, name, command = "claude", "Claude", "claude"
    package, env_key = "@anthropic-ai/claude-code", "ANTHROPIC_API_KEY"
    login_command = ["claude", "auth", "login"]
    login_note = "After approving on your phone, type the code it gives you here."
    credentials = (".claude/.credentials.json",)

    def reply(self, prompt):
        out = self._run(["claude", "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                         "--output-format", "json"], prompt)
        try:
            data = json.loads(out)
        except ValueError:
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

    def reply(self, prompt):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "reply"
            self._run(["codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
                       "--color", "never", "--output-last-message", str(out), "-"], prompt)
            return out.read_text() if out.exists() else ""


class Gemini(Agent):
    key, name, command = "gemini", "Gemini", "gemini"
    package, env_key = "@google/gemini-cli", "GEMINI_API_KEY"

    def reply(self, prompt):
        out = self._run(["gemini", "--approval-mode", "plan", "--skip-trust", "--output-format", "json"], prompt)
        try:
            data = extract_json(out)
        except Invalid:
            raise AgentError("Gemini returned something unreadable.")
        if data.get("error"):
            raise AgentError(self.redact(str(data["error"])[:600]))
        return data.get("response", "")


ALL = {a.key: a for a in (Claude, Codex, Gemini)}
