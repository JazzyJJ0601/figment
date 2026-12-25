<div align="center">

<img src="docs/images/banner.png" alt="Figment Linux. Imagine it. Then boot it." width="100%">

**A tiny Linux that interviews you, then builds your dream OS with AI.**

![Status](https://img.shields.io/badge/status-early%20preview-e06aa6)
![Built on](https://img.shields.io/badge/built%20on-Arch%20Linux-5cc8e0)
![AI](https://img.shields.io/badge/AI-Claude%20%7C%20ChatGPT%20%7C%20Antigravity-9a86e8)
![Licence](https://img.shields.io/badge/licence-MIT-ffb870)

[What it made](#-one-conversation-one-os) ·
[How it works](#-how-it-works) ·
[Your helper](#-an-ai-that-lives-in-your-os) ·
[Drivers](#-graphics-drivers) ·
[Try it](#-try-it) ·
[Design](docs/DESIGN.md)

</div>

---

Most distros hand you someone else's idea of a computer. Figment starts as almost nothing: a text screen, your Wi-Fi
and the AI of your choice. It asks what you have always wanted, draws up a blueprint, and builds the whole thing in one
go while you watch.

## 🌧 One conversation, one OS

This is **Drizzle**. Nobody designed it by hand. Someone told Figment:

> *"Writing stories and making music late at night. I am new to Linux."*
>
> *"A rainy night in a neon city, but calm and cosy."*

…answered twelve more questions, and got this:

<div align="center">
<img src="docs/images/desktop.png" alt="The Drizzle desktop, built by Figment" width="100%">
</div>

<!-- GALLERY -->

*Real screenshots from a test virtual machine, designed by Claude through Figment.*

## ✨ How it works

### 1. It interviews you

Every question grows out of your last answer. Pick an option, type your own, or say "surprise me".

<img src="docs/images/interview.png" alt="Figment asking a tailored question" width="100%">

### 2. You approve a blueprint

Your whole OS on one page, in its real colours. Change anything. **No disk is touched until you say yes.**

<img src="docs/images/blueprint.png" alt="The blueprint for Drizzle" width="100%">

### 3. It builds, and you watch

Ten milestones, live progress, and sneak peeks: real screenshots of your unfinished desktop, painted straight onto the
text screen.

<img src="docs/images/build.png" alt="Build milestones and a sneak peek" width="100%">

### 4. You meet it

Reboot into a complete OS that was made for you.

## 🛟 An AI that lives in your OS

Type `figment` in any terminal. Your AI already knows your design and your hardware, and it has administrator access to
fix whatever is left.

<img src="docs/images/helper.png" alt="The built-in Figment helper" width="100%">

| Command | What it does |
|---|---|
| `figment` | Open the helper |
| `figment ask "make the text bigger"` | Ask for anything |
| `figment check` | Look for problems |
| `figment undo` | Go back to an earlier point and keep your files |

It saves a restore point before every session, and asks for your password so other apps cannot quietly get root.

## 🎮 Graphics drivers

Figment finds every graphics chip and sets up drivers for each one, including laptops with two.

| Graphics | What you get |
|---|---|
| Intel | Mesa, Vulkan, video playback support |
| AMD | Mesa and Vulkan |
| NVIDIA GTX 16, RTX 20 and newer | NVIDIA's current driver |
| Older NVIDIA | Open-source driver, because NVIDIA's current one dropped these cards |

## 🔒 Built to be careful

- **The AI never gets a shell during setup.** It writes a plan. Figment checks it, then runs it in a sandbox that cannot
  see your disks.
- **Ordinary tested code** handles disks, encryption, the boot loader and accounts.
- **Bad steps are undone.** Figment rolls back, tells the AI what broke, and tries again.
- **Interrupted builds carry on** from the last finished milestone.
- **Erasing a disk** means typing its name first.

## 🚀 Try it

> [!WARNING]
> Figment is an early preview, tested only in virtual machines so far. Use a VM or a spare computer, and back up anything
> you care about.

You need a 64-bit Intel or AMD PC with UEFI, Secure Boot off, at least 4 GB of memory, a 20 GB disk, internet, and a
Claude or ChatGPT account, a Google account for Antigravity, or an API key. A build uses some of your plan or credit.

There is no ready-made download yet. On any 64-bit Linux with `bubblewrap`, `bsdtar` and `curl`, as root:

```bash
tools/setup            # one time: a private toolchain inside work/
tools/build-iso        # makes out/figment-*.iso
```

<details>
<summary><b>For developers</b></summary>

| Path | What is there |
|---|---|
| `src/figment` | The interface, interview, builder and helper: plain Python, no dependencies |
| `iso` | The live image |
| `tools/vm`, `tools/walk` | Start a test VM and walk it through setup |
| `tools/relay` | Let a test VM use your signed-in Claude without putting your login in it |
| `tests` | Run with `tools/shop env PYTHONPATH=src python3 -m pytest tests` |

</details>

## 📜 Licence

[MIT](LICENSE)
