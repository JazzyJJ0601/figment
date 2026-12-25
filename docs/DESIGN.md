# Figment Linux

*Imagine it. Then boot it.*

Status: version 2 of the design, approved. In development.

## The idea

Figment starts as almost nothing: a small text-only Linux that can get online,
prepare a disk and run an AI CLI. The AI interviews you about your dream
computer, writes the design down, and builds it in one go once you approve.
You watch the milestones and sneak peeks on the text screen, then reboot into
an OS that was made for you.

## The journey

1. **Wake.** Boot the USB to a text screen. Pick keyboard, language and Wi-Fi.
2. **Choose a mind.** Claude, ChatGPT (Codex) or Google Antigravity. Figment installs that
   CLI. Sign in with a QR code scanned by phone, or paste an API key.
3. **Choose a place.** Pick a disk: use all of it, or use existing free space.
   Nothing is written yet.
4. **Dream.** The interview (below).
5. **Blueprint.** The whole design on one page. Change anything, then approve.
   Erasing a disk needs its name typed in full.
6. **Build.** One run, with milestones and sneak peeks.
7. **Meet it.** Reboot into the finished OS, with the built-in helper ready to
   change or fix anything you ask.

## The interview

One question at a time. Number keys to choose, or type anything. Every question
has "surprise me" and "go back". The AI picks each next question from the
earlier answers, and must cover all of these before it can finish:

| Topic | Examples |
|---|---|
| You | What the computer is for, how comfortable you are with Linux |
| Feel | Mood, colours, light or dark, calm or flashy, what you loved before |
| Desktop | Floating or tiling windows, panels, launcher, animations |
| Input | Shortcuts, mouse or keyboard first, touchpad |
| Apps | Browser, games, coding, music, art, office |
| Hardware | Graphics drivers, screens, printers, Bluetooth (mostly detected) |
| Privacy | Disk encryption, login style, firewall |
| Upkeep | Update style, backups, how much the AI may do later |
| Identity | The name of your OS, boot splash, wallpaper, sounds |

Someone who says "gaming" gets asked about Steam and controllers. Someone who
says "writing" does not.

## The build screen

```
 FIGMENT  building "Nightjar"                         6 of 10

  [x] Prepare disk                 [x] Graphics and sound
  [x] Base system                  [>] Desktop
  [x] Boot loader                  [ ] Look and feel
  [x] Your account                 [ ] Your apps
                                   [ ] Self-test
                                   [ ] Finishing touches

  Now    Setting up your tiling layout and shortcuts
  Done   Sound works, NVIDIA driver installed

  SNEAK PEEK 3   your colours
  ####  ####  ####  ####   midnight, moss, amber, bone

  [P] peeks   [L] full log   [S] pause
```

Peeks begin as palettes, layouts and text previews. Once the desktop exists,
Figment starts it off-screen, takes a real screenshot and shows it on the text
screen. If the graphics hardware cannot do that, it shows a text preview.

## How it works

| Part | Job |
|---|---|
| Live image | Minimal Arch Linux that boots straight into Figment |
| `figment` | The text interface: setup, interview, blueprint, build screen |
| Agent adapters | One small adapter each for Claude, Codex and Antigravity |
| Blueprint | A `dream.toml` file: the full approved design |
| Builder | Runs milestones, checks each one, saves a restore point |

**Why Arch.** It has a very wide choice of current packages, works with NVIDIA
and Steam, and installs from almost nothing. Alpine is smaller, but its
different C library causes trouble with games and many closed-source apps.

**Who does what.** Ordinary, tested code handles disks, encryption, the boot
loader and user accounts. The AI handles design, packages, configuration and
theming. A model never decides which disk to erase.

## Graphics drivers

Figment detects every graphics chip and installs drivers for all of them, so
laptops with two chips work too. This is plain tested code, not AI guesswork.

| Graphics | Driver |
|---|---|
| Intel | Mesa, Vulkan and video playback support |
| AMD | Mesa and Vulkan |
| NVIDIA GTX 16, RTX 20 and newer | NVIDIA's current driver, with switching on laptops |
| Older NVIDIA | Open-source driver: NVIDIA's current one dropped these cards |
| Virtual machines, unknown cards | Generic drivers, so there is always a picture |

32-bit drivers are added when the design includes Steam or Wine.

## Looks

- Wallpapers are real photographs from a hand-picked list in Arch's packages.
- If the computer is fast enough and the person says yes, the AI may model one in
  Blender instead. Blender is removed afterwards.
- After the look and app milestones, Figment shows the AI its own screenshots so
  it can improve the design. A change that breaks something is undone.

## Living beside Windows

- Figment installs into empty space only. It never resizes or writes to a Windows
  partition; it explains how to make room from inside Windows.
- It keeps its own boot partition, so Windows' boot files stay untouched.
- The start menu shows both systems for eight seconds.

## The Windows USB maker

One small program with no installer. It lists USB drives and memory cards only,
refuses the Windows drive and anything it cannot identify, warns that the chosen
drive is wiped, and defaults to "No". Large or fixed drives need ERASE typed out.
It checks the drive is still the same one before writing, then reads every byte
back. The first block is written last, so a half-written drive never starts.

## The built-in helper

The finished OS includes a `figment` command, an app icon and, where the
desktop allows it, a Super+F1 shortcut.

- **Ask for anything.** Opens your chosen AI with administrator (root) access,
  already briefed on your design, your hardware and any known problems.
- **Fix what is wrong.** A health check runs after each start and looks at
  drivers, sound, network and failed services. The AI starts from its results.
- **Undo.** A restore point is saved before every session. Undo puts system
  files back and leaves personal files alone.
- **Switch AI** at any time.

Opening it asks for your password, so other apps cannot quietly get root.

## Safety

- No disk is touched before the blueprint is approved.
- The AI writes a plan. Figment checks it and runs it in a sandbox that cannot
  see any disk. The AI CLI itself also runs in a sandbox during setup, away from
  the disks and your passwords.
- Each milestone has a check. On failure the AI gets the error and a limited
  number of retries, then Figment returns to the last restore point and asks.
- An interrupted build resumes from the last finished milestone.
- Sign-in details stay in memory, are never logged, and are copied to the new
  OS only if you say yes.
- The blueprint can be shared: it holds no passwords or keys.

## Known limits

- It needs internet and an AI account. A build uses up plan allowance or API
  credit.
- Two people with the same blueprint get similar systems, not identical ones,
  because the AI writes part of the configuration and packages keep moving.
- First version: 64-bit Intel/AMD PCs with UEFI. Secure Boot must be off.

## Build plan

1. Text interface, with a pretend agent so every screen can be tested offline.
2. Bootable live image, started in a VM.
3. Disk setup and base install onto a virtual disk.
4. Claude adapter, interview and blueprint.
5. Full build with milestones, restore points and peeks.
6. Codex and Antigravity adapters.
7. End-to-end VM tests, including unplugged network, failed step and
   interrupted build.

All testing happens in a VM with virtual disks. The development machine's own
disks, boot loader and installed packages are not changed.

**Done means:** in a VM, a person can go from the blank boot screen to their own
working desktop without typing a Linux command.
