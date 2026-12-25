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

…answered twelve more questions, and got this, on a real photograph of a city at night:

<div align="center">
<img src="docs/images/desktop.jpg" alt="The Drizzle desktop: a city at night over dark water, with a menu of eight line icons" width="100%">
</div>

<table>
<tr>
<td width="50%"><img src="docs/images/writing.jpg" alt="Writing a story on a plain dark page"></td>
<td width="50%"><img src="docs/images/files.jpg" alt="The file manager in the same style"></td>
</tr>
<tr>
<td><b>Write.</b> "Just my words on a dark page", exactly as asked.</td>
<td><b>Files.</b> The same type, icons and colours, all the way through.</td>
</tr>
<tr>
<td><img src="docs/images/record.jpg" alt="Audacity in Drizzle's colours"></td>
<td><img src="docs/images/helper.jpg" alt="The built-in Figment helper"></td>
</tr>
<tr>
<td><b>Record.</b> A studio, one tap away.</td>
<td><b>Help.</b> An AI that can fix the computer it built.</td>
</tr>
</table>

*Real screenshots from a test virtual machine, designed by Claude through Figment.*

## ✨ How it works

### 1. It interviews you

Every question grows out of your last answer. Pick an option, type your own, or say "surprise me". At the end, add
anything the questions missed, in your own words.

<img src="docs/images/interview.png" alt="Figment asking a tailored question" width="100%">

### 2. You approve a blueprint

Your whole OS on one page, in its real colours. Change anything. **No disk is touched until you say yes.**

<img src="docs/images/blueprint.png" alt="The blueprint for Drizzle" width="100%">

### 3. It builds, and you watch

Ten milestones, live progress, and sneak peeks: real screenshots of your unfinished desktop, painted straight onto the
text screen.

**Then it looks at its own work.** Figment shows the AI those screenshots and asks what a strict art director would say.
It improves the design and looks again, up to three times. If a change breaks anything, the working version comes back.

<table>
<tr>
<td width="50%"><img src="docs/images/first-try.jpg" alt="First try: harsh colours, menu covering the skyline"></td>
<td width="50%"><img src="docs/images/after-review.jpg" alt="After review: natural light, menu resting on the water"></td>
</tr>
<tr>
<td><b>First try.</b> Harsh colours, and the menu hides the city.</td>
<td><b>After its own review.</b> Natural light, and the menu rests on the water.</td>
</tr>
</table>

### 4. You meet it

Reboot into a complete OS that was made for you.

## 🛟 An AI that lives in your OS

Type `figment` in any terminal. Your AI already knows your design and your hardware, and it has administrator access to
fix whatever is left.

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

## 🎨 Designed, not generated

- **Real photographs.** Wallpapers come from 32 hand-picked pictures in Arch's own packages. If your PC is fast enough
  and you say yes, the AI can model one just for you in 3D instead.
- **One idea, one accent colour, one icon set.** No glow, neon outlines, gradients or toy icons.
- **It sees what it made**, and has to fix what is not good enough.

<img src="docs/images/lake-3d.jpg" alt="A foggy mountain lake before sunrise, with one lit cabin window" width="100%">

*Modelled in 3D by Claude with Figment's own rules, from one line: "A foggy mountain lake just before sunrise, very quiet."*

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

### From Windows

1. Download **[Figment-USB.exe](https://github.com/JazzyJJ0601/figment/releases/latest/download/Figment-USB.exe)** and
   plug in a USB drive of 2 GB or more.
2. Open it, pick the drive, and let it work. It downloads Figment, writes it, and checks every byte.
3. Press **Restart into Figment**, then choose **Use a device** and your USB drive.

<img src="docs/images/usb-maker.png" alt="The Figment USB maker" width="60%">

> [!CAUTION]
> The USB drive you pick is **wiped completely**. Copy anything you want to keep off it first.

The program only lists USB drives and memory cards. Drives inside your computer never appear, a drive with Windows on it
is refused, large drives need the word ERASE typed out, and "No" is always the default answer. It is new and not signed,
so Windows may show a SmartScreen warning: choose "More info", then "Run anyway".

### From Linux or a Mac

Download [figment.iso](https://github.com/JazzyJJ0601/figment/releases/latest/download/figment.iso) and write it to a USB
drive with a tool such as [balenaEtcher](https://etcher.balena.io).

### Keeping Windows

Figment can live beside Windows. Shrink your Windows drive to leave at least 20 GB free (Figment shows you how), then choose
**Keep Windows**. It uses only the empty space, never writes to the Windows partitions, and gives you a menu at every start.
If you use BitLocker, have your [recovery key](https://aka.ms/myrecoverykey) ready. Back up first, as with any new system.

### Build it yourself

On any 64-bit Linux with `bubblewrap`, `bsdtar` and `curl`, as root:

```bash
tools/setup            # one time: a private toolchain inside work/
tools/build-iso        # makes out/figment-*.iso
tools/build-usb-maker  # makes out/Figment-USB.exe
```

<details>
<summary><b>For developers</b></summary>

| Path | What is there |
|---|---|
| `src/figment` | The interface, interview, builder and helper: plain Python, no dependencies |
| `iso` | The live image |
| `usb` | The Windows USB maker: one C file, and its safety rules with tests |
| `tools/vm`, `tools/walk` | Start a test VM and walk it through setup |
| `tools/relay` | Let a test VM use your signed-in Claude without putting your login in it |
| `tests` | Run with `tools/shop env PYTHONPATH=src python3 -m pytest tests` |

</details>

## 📜 Licence

[MIT](LICENSE). The city photograph in the screenshots comes from
[Budgie Backgrounds](https://github.com/BuddiesOfBudgie/budgie-backgrounds) (CC0).
