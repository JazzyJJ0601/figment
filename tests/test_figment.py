import json

import pytest

from figment import agents, blueprint, builder, hardware, prompts
from figment.pretend import BLUEPRINT, Pretend


def card(tmp, name, vendor, device, cls="0x030000"):
    d = tmp / name
    d.mkdir()
    for f, v in (("class", cls), ("vendor", "0x" + vendor), ("device", "0x" + device)):
        (d / f).write_text(v + "\n")


def test_hybrid_gpu_gets_every_driver(tmp_path):
    card(tmp_path, "a", "8086", "a780")
    card(tmp_path, "b", "10de", "2f04")
    card(tmp_path, "c", "10de", "0fff", cls="0x040300")  # NVIDIA's audio device is not a GPU
    cards = hardware.gpus(tmp_path)
    plan = hardware.driver_plan(cards)
    assert len(cards) == 2
    assert {"vulkan-intel", "nvidia-open", "nvidia-prime"} <= set(plan.packages)
    assert not plan.early_kms


@pytest.mark.parametrize("vendor,device,package", [
    ("1002", "744c", "vulkan-radeon"), ("8086", "46a6", "vulkan-intel"), ("10de", "1b80", "vulkan-nouveau"),
    ("10de", "1f08", "nvidia-open"), ("1af4", "1050", "vulkan-swrast")])
def test_each_vendor(vendor, device, package):
    assert package in hardware.driver_plan([hardware.Gpu(vendor, device)]).packages


def test_old_nvidia_is_explained_and_no_gpu_works():
    old = hardware.driver_plan([hardware.Gpu("10de", "1b80")])
    assert old.notes and "nvidia-open" not in old.packages and old.early_kms
    assert "vulkan-swrast" in hardware.driver_plan([]).packages


def test_disks_hide_live_mounted_and_small():
    def disk(path, size=10**12, **kw):
        return {"path": path, "type": "disk", "size": size, "ro": False, "mountpoints": [None], **kw}
    text = json.dumps({"blockdevices": [
        disk("/dev/sda"), disk("/dev/sdb"), disk("/dev/sdc", 10**9), disk("/dev/zram0"),
        disk("/dev/sdd", children=[{"path": "/dev/sdd1", "mountpoints": ["/data"]}])]})
    assert [d["path"] for d in hardware.parse_disks(text, "/dev/sda")] == ["/dev/sdb"]


@pytest.mark.parametrize("path", ["/etc/fstab", "/etc/sudoers.d/x", "/boot/loader/loader.conf", "relative",
                                  "/home/../etc/shadow", "/", "//etc/fstab", "/dev/sda", None])
def test_plan_cannot_touch_protected_paths(path):
    with pytest.raises(blueprint.Invalid):
        blueprint.check_plan({"files": [{"path": path, "content": ""}]})


def test_plan_rejects_option_injection():
    for bad in ({"packages": ["--root=/"]}, {"services": ["--now"]}, {"packages": "vim"}):
        with pytest.raises(blueprint.Invalid):
            blueprint.check_plan(bad)


def test_interview_cannot_end_early():
    with pytest.raises(blueprint.Invalid):
        blueprint.check_question({"type": "done"}, ["apps"])
    assert blueprint.check_question({"type": "done"}, []) == {"type": "done"}


def test_terminal_codes_are_stripped():
    q = blueprint.check_question({"topic": "you", "text": "Hi\033[2J", "options": ["a\n", "b"]}, [])
    assert "\033" not in q["text"] and q["options"][0] == "a "


def test_blueprint_is_valid_toml():
    import tomllib
    b = blueprint.check_blueprint({**BLUEPRINT, "extras": 'quotes " and \\ and ünï'})
    assert tomllib.loads(blueprint.to_toml(b)) == b


def test_bad_reply_is_retried_with_the_reason():
    class Flaky(agents.Agent):
        name, prompts = "Flaky", []

        def reply(self, prompt, pictures=()):
            self.prompts.append(prompt)
            return "nope" if len(self.prompts) == 1 else 'ok {"a": 1}'
    a = Flaky()
    assert a.ask("p", lambda v: v) == {"a": 1}
    assert "rejected" in a.prompts[1]


def test_keys_are_hidden_in_errors():
    a = agents.Claude()
    a.use_key("supersecretvalue")
    assert "supersecret" not in a.redact("bad key supersecretvalue")


def test_private_facts_never_reach_the_ai():
    text = prompts.interview([], {"disk": "/dev/nvme0n1", "gpus": ["AMD"]}, ["you"], 0)
    assert "nvme" not in text


def test_pretend_interview_covers_every_topic():
    a, seen = Pretend(), []
    while True:
        left = [t for t in blueprint.TOPICS if t not in {s["topic"] for s in seen}]
        q = a.ask(prompts.interview(seen, {}, left, len(seen)), lambda v: blueprint.check_question(v, left))
        if q["type"] == "done":
            break
        seen.append({"topic": q["topic"], "text": q["text"], "answer": "x"})
    assert len(seen) == len(blueprint.TOPICS)


def test_setup_sandbox_hides_disks_and_passwords(tmp_path):
    import subprocess
    script = "ls /dev; ls /etc; ls /; touch /usr/x 2>/dev/null && echo WRITABLE; echo hi > /root/ok"
    r = subprocess.run(agents.sandbox(["sh", "-c", script], str(tmp_path)), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    words = r.stdout.split()
    assert not {"shadow", "sda", "nvme0n1", "vda", "mnt", "WRITABLE", "kvm"} & set(words)
    assert (tmp_path / "ok").exists()


@pytest.mark.parametrize("kind,output", [
    ("claude", '{"type": "result", "is_error": false, "result": "hello"}'), ("codex", "hello"),
    ("antigravity", '{"status": "SUCCESS", "response": "hello"}')])
def test_each_adapter_reads_its_cli(kind, output, monkeypatch):
    a = agents.ALL[kind]()
    monkeypatch.setattr(a, "_run", lambda args, prompt, timeout=900: output)
    assert a.reply("x") == "hello"


def test_partitions_are_never_lost():
    """Regression: a full disk was once reported as empty."""
    assert "--tree" in hardware.LSBLK
    disk = {"path": "/dev/sdb", "type": "disk", "size": 10**12, "ro": False, "mountpoints": [None]}
    part = {"path": "/dev/sdb1", "type": "part", "size": 10**12, "ro": False, "mountpoints": [None]}
    with pytest.raises(RuntimeError):
        hardware.parse_disks(json.dumps({"blockdevices": [disk, part]}))
    full = hardware.parse_disks(json.dumps({"blockdevices": [{**disk, "children": [part]}]}))
    assert full[0]["has_data"]
    whole = hardware.parse_disks(json.dumps({"blockdevices": [{**disk, "fstype": "ext4"}]}))
    assert whole[0]["has_data"]
    luks = {**part, "children": [{"path": "/dev/mapper/x", "type": "crypt", "mountpoints": ["/data"]}]}
    assert not hardware.parse_disks(json.dumps({"blockdevices": [{**disk, "children": [luks]}]}))


def test_review_accepts_happy_or_a_plan():
    assert blueprint.check_review({"good": True}) is None
    assert blueprint.check_review({"summary": "Calmer bar"})["summary"] == "Calmer bar"


def test_claude_gets_pictures_and_answers(tmp_path, monkeypatch):
    shot = tmp_path / "a.jpg"
    shot.write_bytes(b"picture")
    claude, sent = agents.Claude(), []
    monkeypatch.setattr(claude, "_run", lambda args, prompt: sent.append(json.loads(prompt)) or
                        '{"type":"system"}\n{"type":"result","is_error":false,"result":"hello"}\n')
    assert claude.reply("look", [str(shot)]) == "hello"
    image, text = sent[0]["message"]["content"]
    assert image["source"]["media_type"] == "image/jpeg" and text["text"] == "look"


def test_photos_are_listed_and_later_parts_see_earlier_files():
    facts = {"user": "sam", "gpus": []}
    made = prompts.made({"/etc/greetd/config.toml": "vt = 1"}, ["true"])
    text = prompts.milestone(prompts.LOOK, BLUEPRINT, facts, ["sway"], "", made)
    assert "/usr/share/backgrounds/Snow-Capped Mountain.jpg" in text and "vt = 1" in text
    assert "elementary-wallpapers" in prompts.blueprint([], facts)


class Stage:
    """Enough of a Builder to try the review loop without a disk."""

    def __init__(self, monkeypatch, replies, broken=()):
        self.events = []
        b = self.b = builder.Builder(BLUEPRINT, {"user": "sam", "gpus": []}, agents.Claude(), self)
        monkeypatch.setattr(b.agent, "ask", lambda prompt, check, pictures: check(replies.pop(0)))
        monkeypatch.setattr(b, "apply", lambda plan: self.apply(plan, broken))
        monkeypatch.setattr(b, "installed", lambda: [])
        monkeypatch.setattr(b, "screenshot", lambda slug, preview: [slug + ".png"])
        monkeypatch.setattr(builder, "small", lambda p: p)
        monkeypatch.setattr(builder.disks, "snapshot", lambda *a: self.events.append("saved"))
        monkeypatch.setattr(builder.disks, "restore", lambda *a: self.events.append("restored"))

    def apply(self, plan, broken):
        self.events.append(plan["summary"])
        if plan["summary"] in broken:
            raise builder.BuildError("no")

    def polish(self):
        plan = {"preview": {"kind": "wlroots", "command": "sway", "scene": ""}}
        self.b.polish("look", "", lambda: None, plan, ["1.png"])
        return self.events

    def peek(self, *args):
        self.events.append(args[3])

    def activity(self, text):
        pass

    note = activity


def test_review_improves_then_stops(monkeypatch):
    stage = Stage(monkeypatch, [{"summary": "calmer"}, {"good": True}])
    assert stage.polish() == ["saved", "calmer", "look-2.png"]


def test_failed_improvement_keeps_the_earlier_version(monkeypatch):
    stage = Stage(monkeypatch, [{"summary": "bad"}, {"good": True}], broken=["bad"])
    assert stage.polish() == ["saved", "bad", "restored"]
    assert stage.b.made["files"] == []


def test_only_whole_restore_points_count(tmp_path):
    (tmp_path / ".snapshots/before-look/root").mkdir(parents=True)
    assert not builder.disks.has_snapshot("before-look", str(tmp_path))
    (tmp_path / ".snapshots/before-look/home").mkdir()
    assert builder.disks.has_snapshot("before-look", str(tmp_path))


def test_extra_wishes_reach_the_design_and_every_part():
    facts = {"user": "sam", "gpus": [], "wishes": "a big clock"}
    assert "a big clock" in prompts.milestone(prompts.APPS, BLUEPRINT, facts, [], "")
    said = [{"topic": "extra", "text": "Anything else you want?", "answer": "a big clock"}]
    assert "a big clock" in prompts.blueprint(said, facts)


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_npm_may_run_the_package_setup(kind):
    """Regression: npm 12 left Claude without its program."""
    agent = agents.ALL[kind]()
    assert f"--allow-scripts={agent.package}" in agent.install_command()[-1]


def test_windows_is_named_and_kept():
    def disk(kind):
        part = {"path": "/dev/sda1", "type": "part", "size": 10**11, "ro": False, "mountpoints": [None], "fstype": kind}
        return {"blockdevices": [{"path": "/dev/sda", "type": "disk", "size": 10**12, "ro": False, "mountpoints": [None],
                                  "children": [part]}]}
    ntfs, locked, linux = (hardware.parse_disks(json.dumps(disk(k)))[0] for k in ("ntfs", "BitLocker", "ext4"))
    assert ntfs["windows"] and not ntfs["bitlocker"]
    assert locked["windows"] and locked["bitlocker"]
    assert linux["has_data"] and not linux["windows"]


def test_3d_wallpaper_needs_permission():
    facts = {"user": "sam", "gpus": []}
    asked = prompts.milestone(prompts.LOOK, BLUEPRINT, {**facts, "wallpaper_3d": True}, [], "")
    assert "blender" in asked and "blender" not in prompts.milestone(prompts.LOOK, BLUEPRINT, facts, [], "")
    assert "blender" not in prompts.milestone(prompts.APPS, BLUEPRINT, {**facts, "wallpaper_3d": True}, [], "")
