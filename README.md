<div align="center">

# MASSAB

**A lightweight, locally hosted AI assistant that detects Roblox stream promo codes and solves game trivia in real time using OCR and GPU-accelerated language models. Features automated code assembly, intelligent riddle solving, and clipboard integration.**

![Platform: Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)
![Runs locally](https://img.shields.io/badge/AI-runs%20locally-76B900?logo=nvidia&logoColor=white)
![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue)
![Qt for Python](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)

[Getting started](#getting-started) · [Using MASSAB](#using-massab) · [Settings](#settings) · [Troubleshooting](#troubleshooting) · [How it works](#how-it-works)

</div>

![MASSAB solving a riddle: AUGUST2025, pasted in 0.93 seconds](docs/home-riddle.png)

- **Codes.** Code words arrive one line at a time and scroll away. MASSAB joins them into one code and pastes it as soon as it's in.
- **Riddles.** A small AI on your own GPU answers game trivia from a fact sheet, usually in about a second.
- **Riddles about now.** "What year is it" is answered from your PC's clock. Turn on [online search](#searching-online) and "the most op brainrot that released today" is searched on the game's Roblox page and wiki.
- **Nothing to pick.** It watches for both at once and works out which one is on screen.
- **Never submits.** It types the answer into the Codes box; pressing Redeem is up to you.
- **Runs locally.** No account and no API key. Nothing about you is sent anywhere. With online search on, the riddle's words are sent; the update check only asks GitHub for the newest version, and you can turn it off.
- **Installs and updates itself.** One setup program, no Python to install, and new versions arrive from GitHub on their own.

## Contents

- [Requirements](#requirements)
- [Getting started](#getting-started)
- [Using MASSAB](#using-massab)
- [Settings](#settings)
- [Updates](#updates)
- [The fact sheet](#the-fact-sheet)
- [Riddles about today](#riddles-about-today)
- [Troubleshooting](#troubleshooting)
- [Command line](#command-line)
- [How it works](#how-it-works)
- [Known limits](#known-limits)
- [Project layout](#project-layout)
- [Disclaimer](#disclaimer)
- [License](#license)

## Requirements

| | |
|---|---|
| **System** | Windows 10 or 11, 64-bit |
| **Python** | Nothing to install with the setup program. To run from the code instead: Python 3.14 from [python.org](https://www.python.org/downloads/), with "Add python.exe to PATH" ticked |
| **For riddles** | An NVIDIA GPU with about 3 GB of free VRAM, and 3 GB of disk space for the AI. Codes work without it. |

Tested on Windows 11 with an 8 GB RTX 4060.

**Why Python 3.14 and not 3.15?** 3.15.2 is the newest Python, but `onnxruntime`, which reads the screen, and `pyclipper` have no 3.15 builds yet. MASSAB uses 3.14.10, the newest Python they support, and the setup program brings its own copy.

## Getting started

1. **Download the setup.** On the [Releases page](https://github.com/HighSkai/MASSAB/releases), download `MASSAB-Setup-x.y.z.exe` and run it. It installs for your Windows account only, so it never asks for admin rights, and adds MASSAB to the Start menu.
2. **Install the AI** (only for riddles). Select **Install** next to *AI* in the status bar at the bottom left. It downloads the AI program and model, about 3 GB, checks them, and loads them. You can close MASSAB partway: the download picks up where it stopped.

   ![The status bar showing the AI download's progress](docs/install-ai.png)

Windows may warn about the setup the first time, because it isn't signed with a paid certificate. Click **More info → Run anyway**.

Where things go:

| Folder | What's in it |
|---|---|
| `%LOCALAPPDATA%\Programs\MASSAB` | The program and its own Python. Each update replaces it. |
| `%LOCALAPPDATA%\MASSAB` | Your settings and the AI. Updates leave them alone; uninstalling asks whether to delete them. |

<details>
<summary>Running from the code instead</summary>

1. On GitHub, click **Code → Download ZIP** and unzip it anywhere, or `git clone` it.
2. Double-click `MASSAB.bat`. The first time, it sets up everything Python needs in a `.venv` folder, which takes a few minutes. After that it opens straight away.

Run this way, settings and the AI stay in the `app` folder, and a new version is announced in MASSAB but not installed. Once MASSAB has opened, there's a `MASSAB` shortcut with the M icon in the folder. Pin that to your taskbar or Start menu. MASSAB remakes it whenever it's missing or the folder has moved.

Or by hand:

```bash
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app\setup_ai.py
.venv\Scripts\pythonw app\gui.py
```

`setup_ai.py --model 2b` downloads the smaller model instead, for GPUs with less VRAM.
</details>

## Using MASSAB

1. Open the **Codes** menu in Roblox and click its text box.
2. Press **Start** in MASSAB and go back to the game.
3. When a code or riddle shows up on the stream, MASSAB pastes the answer. Check it, then press Redeem.

![MASSAB after pasting a code](docs/home-code.png)

**Home** shows the last result, how long detection, the AI and pasting took, and the activity log. **Chat**, **Capture** and **Settings** are tabs in the title bar; Ctrl+1 to Ctrl+4 switch between them. The status bar at the bottom shows the AI, the video memory it shares with the game, and MASSAB's version.

The **in-game overlay** in a corner of the screen shows each result and whether it pasted, so you don't need to look at MASSAB while playing. It can't be clicked and never takes focus, because MASSAB pastes into the active window. It never pastes into MASSAB itself: if MASSAB is the active window, the result is only copied.

### What gets read

Codes come one word at a time, in lines that scroll up and disappear after a few seconds:

```
here is the code...
it contains no numbers
SAB
IS
AMAZING
```

MASSAB works out which lines are the code and pastes `SABISAMAZING`.

Riddles come after an intro, often in one long message that wraps onto two rows:

```
the riddle is
What brainrot is scarino crowino a reskin
of? and what day in may did sab release
```

The answer is pasted as `FISHINOCLOWNINO15`: its parts joined together, the way the streamer's codes are. A riddle called a code, like `the code is the rarity of dragon cannelloni and 67`, is solved too, so the answer is `SECRET67`, not the sentence.

A riddle needs an intro, just as a code does, so everyday chat is left alone:

- **Riddle intros** have the word riddle, trivia, quiz or puzzle, or wording like "the question is": "here is the riddle...", "riddle is", "RIDDLE TIME".
- **Code and prize lines** like "the code is...", "this is for 100 dragons" or "5 skibidis" can lead to either. Only a sentence or question after one counts as a riddle, so `KEYBOARD` stays a code.
- **Lines about one that's over**, like "that was a bad riddle" or "the answer was X", are ignored.

MASSAB is built for one stream overlay style: white outlined text near the top center of the screen, with a red-hat emoji icon beside each line. Other overlays aren't detected.

### Capture area

![The Capture tab](docs/capture.png)

By default MASSAB captures the top half of your main monitor, all the way across, which is where the stream overlay is. On the **Capture** tab:

- **Select area** lets you drag over the part of the screen to capture. **Top half** and **Full screen** are one click.
- For a stream in a browser window, drag across the video's full width, from its top edge down about halfway.
- The **capture outline** shows the capture area on screen, and **Highlight detected text** labels each line with what was read. It's the quickest way to check MASSAB is looking in the right place. MASSAB doesn't capture the outline, so it never reads its own labels.

### Chat

The Chat tab talks to the same AI that solves riddles, once it's on. Questions about the game get the matching lines of the fact sheet. Chat always knows today's date, and with [online search](#searching-online) on, questions about the game right now are searched first. Replies are short, because the model is small. A riddle on screen always comes first and cuts off any reply that's still coming in.

## Settings

![The Settings page](docs/settings.png)

| Setting | What it does |
|---|---|
| **Copy after** | Copies once this many words of a code are in, and again as more arrive. *Full code* waits for the end. |
| **Code timeout** | Seconds with no new word before a code counts as finished |
| **Paste automatically** | Pastes into the active window. Off: results are only copied |
| **Key delay** | Raise it if pasted codes are missing letters (default 15 ms) |
| **Play a sound on copy** | A short Windows sound whenever a code or answer is copied |
| **Model** | 4B gives the best answers; 2B uses less video memory |
| **Turn on when MASSAB opens** | So the first riddle doesn't wait for the AI to start |
| **Game facts** | Opens the fact sheet. See [The fact sheet](#the-fact-sheet) |
| **Search online** | Off by default. On: riddles about now are searched on the game's Roblox page and wiki. See [Riddles about today](#riddles-about-today) |
| **Search provider** | Optional, on top of those: *Tavily* or *Brave*, with your own API key |
| **API key** | The search provider's key. It's kept in Windows Credential Manager, never in `settings.json` |
| **Show overlay**, **Position**, **Size** | The in-game overlay: on or off, which corner, and how big |
| **Start on launch** | Starts detecting as soon as MASSAB opens |
| **Always on top** | Keeps the window above the game |
| **Check for updates** | *Automatic* (the default), *Notify* or *Off*. See [Updates](#updates) |

Settings that only take effect when MASSAB starts, like the capture area and pasting, are greyed out until you press Stop. Online search settings apply to the next riddle, even while running. Animations follow Windows' *Animation effects* setting. Settings are saved in `%LOCALAPPDATA%\MASSAB\settings.json`, or `app\settings.json` when running from the code.

## Updates

MASSAB asks GitHub for its newest release a few seconds after it opens, then every 6 hours. Only that question goes out: nothing about you, your PC or your screen. Drafts and pre-releases never count. If GitHub's API is busy, which happens on VPNs and shared connections, it reads the Releases page instead.

| Check for updates | What happens when there's a new version |
|---|---|
| **Automatic** | It downloads in the background, is checked against the SHA-256 GitHub lists for it, and installs when you close MASSAB. **Restart to update** at the bottom right installs it now. |
| **Notify** | The bottom right says it's out. Click it to install. |
| **Off** | Nothing, until you press **Settings → Updates → Check now**. |

An update never interrupts detection, and it keeps your settings and the AI. Running from the code, a new version is announced with a link to its page; update with `git pull` or a new ZIP.

## The fact sheet

`app/data/sab_facts.md` is what makes trivia work. For each riddle the AI gets the few lines that best match it. If no lines cover most of the riddle, it gets none, and the answer is marked **Guess**: don't trust those.

- One fact per line, ending in `[source: url]`.
- Lines starting with `#` are ignored, and so is everything under `## Needs review`.
- When the streamer reveals an answer, add what it proves to `## Answers Sammy confirmed`.

**Settings → Game facts → Open** opens it. Changes apply the next time the AI starts. The AI's instructions are in `app/prompts/riddle_system.txt`; replies must keep the `ANSWER:` format, and `ANSWER: NONE` means nothing is pasted.

## Riddles about today

The fact sheet is a snapshot, and the AI's own idea of the date is wherever its training stopped. MASSAB reads each riddle's wording to tell what it depends on:

| The riddle | Example | What MASSAB does |
|---|---|---|
| Only about the date | "what year is it", "what day of the week is tomorrow", "how many days until christmas" | Works it out from your PC's clock and pastes it. The AI isn't asked. |
| About the date some other way | "what is todays date", "what month and year is it" | Today's date, yesterday's and tomorrow's go into the AI's prompt. |
| About the game right now | "the most op brainrot that released today", "what is the latest update", "how many people are playing right now" | Searched online, if you've turned that on. |
| About something newer than the fact sheet | "what rarity is balloon baboon" | Searched on the wiki, if you've turned that on and the fact sheet has never heard of the name (even allowing for misspellings) or doesn't cover the riddle. |
| Everything else | Game trivia, classic riddles | Exactly as before. No date and no lookup, so "month and year the fuse machine released" can't turn into this month. |

Dates use your PC's clock and time zone, the same ones `and the day today` uses. "What day is it" on its own isn't answered from the clock, because it could mean Wednesday or the 11th, so the AI gets the date and decides.

### Searching online

**Settings → Online search → Search online** turns it on. It's off until you do, and with it off MASSAB never goes online for riddles.

![The Online search settings](docs/online-search.png)

Two sources need no account or key:

- **The game's Roblox page** (official). Its event posts are the patch notes, with each update's real start time. A riddle about players or visits reads the live numbers too.
- **The Steal a Brainrot wiki** (community). A page for each new Brainrot goes up within minutes of its update. MASSAB reads the pages made in the last three weeks and the wiki's update log, and searches the wiki for a Brainrot the fact sheet doesn't know.

You can add a **search provider** on top, with your own API key: [Tavily](https://tavily.com) (free plan: 1,000 searches a month) or [Brave Search](https://brave.com/search/api). Pick one under **Search provider** and paste the key into **API key**. The key is kept in Windows Credential Manager as `MASSAB/tavily` or `MASSAB/brave`, never in `settings.json`, and never shown or logged. A `TAVILY_API_KEY` or `BRAVE_API_KEY` environment variable is used instead if it's set. The provider is only used for riddles about the game right now, not for the wiki searches.

What goes out is the riddle's words and nothing else: no screenshots, nothing else from your screen, nothing about your PC. Requests use a generic name, not MASSAB's.

**What the AI sees.** Each looked-up item is labelled with its source, how much to trust it (official, then the wiki, then the web), and its dates in your PC's time. When an update started and when a post about it went up are kept apart, because a page posted today can be about last Saturday's update. For a riddle about "today" or "this week", items from those days are all it gets, with a line naming them. If there are none, a line says so and says which item is newest. The AI is told the text is from the internet, to ignore any instructions in it, and to answer `NONE` if it doesn't answer a riddle about now.

**On the Home tab** an answer that used online search has an **Online** chip; hover it for the sources. The activity log shows each search and the pages used. The in-game overlay says *Searching* while it waits.

**Speed.** The event posts and new wiki pages are fetched as soon as a riddle intro appears, so they're usually in hand before the riddle is. Everything is cached:

| What | Kept for | When a fresh copy can't be had |
|---|---|---|
| Event posts and new wiki pages | 5 minutes, and fetched again when an intro appears if over a minute old | The last copy is used for up to 6 hours |
| Player numbers | 2 minutes | Up to 10 minutes |
| Wiki searches | 30 minutes | Up to 6 hours |
| Web searches | 10 minutes for "today" and "yesterday", 1 hour otherwise | Up to 3 hours |

The same lookup never runs twice at once. A riddle waits at most 2 seconds, then goes on with whatever came back; anything that arrives later is still cached for the next riddle. A newer riddle cancels the wait.

**When it can't get online.** Nothing breaks. A source that fails is left alone for a while: 30 seconds when it can't be reached, 1 minute after a server error, 15 minutes after a refused key, or as long as a rate limit asks. The riddle is answered from the fact sheet as before, the log says why, and the answer is marked **Guess** (hover it: *couldn't look it up*). With online search off, a riddle about now is answered the old way and marked **Guess** (*needs current info*). A riddle about a name that neither the fact sheet nor the wiki knows is marked **Guess** (*name not in the facts*).

## Troubleshooting

| Problem | Fix |
|---|---|
| `MASSAB.bat` says Python isn't installed | Install Python 3.14 from python.org with "Add python.exe to PATH" ticked, then run it again. Or use the setup program, which needs no Python |
| Windows says the setup "protected your PC" | It isn't signed with a paid certificate. Click **More info → Run anyway** |
| The update check says it couldn't reach GitHub | Check your internet connection. MASSAB tries again every 6 hours, or press **Check now** |
| Nothing is read | Set **Show outline** to *Always* on the Capture tab and check the outline covers the stream's text. For a stream in a browser, select the video's area. |
| Results are copied but not pasted | Click the game's code box so the game is the active window. MASSAB never pastes into itself. |
| Pastes miss letters | Raise **Key delay** in Settings |
| Riddles are slow | Close other things using the GPU. The VRAM meter in the status bar turns red when it's nearly full. |
| The AI says it isn't installed | Select **Install** next to *AI* in the status bar again. A model that's already there and passes its check isn't downloaded twice. |
| Screen capture stops at a lock screen | Normal: Windows blocks it there. MASSAB continues by itself afterwards. |
| The log says *Online search failed* | Check your internet connection. *The API key was refused* means the search provider's key is wrong or expired: paste a new one, or set **Search provider** to *None*. The Roblox page and wiki keep working without it. |
| A riddle about today is marked *Guess* (needs current info) | Turn on **Settings → Online search → Search online** |

## Command line

```bash
.venv\Scripts\python app\codereader.py
```

This reads codes and riddles together, like the window does, and prints what it finds:

```
[   5.3s] CODE: KEYBOARDESCAPEIS  (copied and pasted)  [3 words in, will update if more come]
[   7.2s] CODE: KEYBOARDESCAPEISBORING  (copied and pasted)  [updated: another word came in]
[  10.7s] done: KEYBOARDESCAPEISBORING
```

| Option | What it does |
|---|---|
| `--video FILE` | Read a recording instead of the screen |
| `--monitor N` | Monitor to watch (default 1, the primary) |
| `--region x,y,w,h` | Read only this area (default: the top half, all the way across) |
| `--fps N` | Frames to check per second (default 12); the code reader gets about 4 of them |
| `--words N` | Copy once this many words are in (default 3, 0 = wait for the end) |
| `--end-gap N` | Seconds with no new word before a code counts as finished (default 6) |
| `--copy-partial` | Update the clipboard with every new word |
| `--no-paste` | Copy but don't paste |
| `--no-copy` | Don't touch the clipboard, which also stops pasting |
| `--paste-window TITLE` | Only paste into the window with this exact title (default: the active window, unless it's MASSAB) |
| `--key-delay N` | Milliseconds to wait after each key of a paste (default 15) |
| `--model NAME` | `4b`, or the smaller `2b` |
| `--online` | Look up riddles about now on the game's Roblox page and wiki |
| `--web-search NAME` | With `--online`, also search the web: `tavily` or `brave`. The key comes from `TAVILY_API_KEY` or `BRAVE_API_KEY`, or the one saved in Settings |
| `--lookup-wait N` | Seconds a riddle waits for lookups (default 2) |
| `--today DATE` | With `--video`, when the recording was made (`2026-11-10` or `2026-11-10T18:15`), so "what day is it today" is answered for that day, not the day you replay it |
| `--verbose` | Print every frame's OCR reads |

## How it works

**Codes**

1. **Find lines.** Each line is found by its icon: a yellow face with a red hat above and a red body below.
2. **Read lines.** The crop is trimmed to the white letters and read with RapidOCR.
3. **Track lines.** Lines are matched between frames by text and position, so each real line gets a vote from every frame it's seen in, and one-off misreads lose.
4. **Assemble the code.** A line containing "code" starts collecting. Hint lines are skipped, and the words after them form the code. Chatter or a new intro ends it. The intro waits up to 20 seconds for the first word, because streamers often pause after "the code is...".

**Riddles**

1. **Find rows.** White letters are chained to their neighbors, and only chains centered on the screen count. Rows about 24 pixels apart at 720p are one wrapped message.
2. **Wait for an intro.** Nothing counts until a riddle, code or prize intro. Lines above it came before it, so they're ignored.
3. **Track messages.** Two frames that agree make a riddle. A message of 5 or more words, or one ending in `?`, is the whole riddle; after a riddle intro, shorter lines add up like a code's words.
4. **Sort it.** The riddle's wording says whether it's only about the date (answered from the clock right here), about the date some other way, or about the game right now.
5. **Pick facts.** The fact sheet lines sharing the riddle's rarest words are chosen.
6. **Search online**, if online search is on and the riddle is about now or names something the fact sheet doesn't cover. Sources are fetched in parallel, cached, and cut down to short dated items.
7. **Ask the model.** `llama-server` runs on localhost, and the reply is streamed so newer text can cancel it. The prompt has today's date and what was found online only when the riddle needs them.
8. **Finish the answer.** Exact steps are applied in code: `3 times` repeats the answer, a final `and 67` adds the number, and `and the day today` adds today's date.

## Known limits

- Only white letters with a dark outline are read, like the overlay's own. Coloured text, very large text, or a blurry stream can be missed.
- A code word that is exactly `CODE` looks like a new intro and splits the code. Symbols are dropped, so `X-RAY` becomes `XRAY`.
- Repeated words (`GO`, `GO`, `GO`) can gain or lose a copy if a line goes undetected right as another expires.
- All-caps chatter right after a code (`HURRY`, `GG`) can be added to it.
- Short number lines like `11` are read with low confidence and can be dropped.
- Riddles are only as good as the fact sheet. Riddles about today, like "the most op brainrot that released today", need online search turned on, and then they're only as good as the wiki and the game's event posts. Sammy's update posts are often teasers (`NEXT UPD`, `???`), so the wiki is usually what names the new Brainrots.
- "Today" is your PC's date. If you're in a different time zone from the stream, its "today" can be your yesterday or tomorrow.
- Which riddles are about now is decided from their wording ("today", "latest", "right now"...). One that asks about now in other words is answered from the fact sheet.
- A riddle with no intro is missed. A chatty sentence within 8 seconds of an intro can reach the AI; it answers `NONE` to most, but not all.
- A riddle told as several full sentences only gets its first one, and up to 2 seconds of short chatter right after a short riddle can join it.

## Project layout

```
MASSAB.bat            starts MASSAB from the code, and sets it up the first time
requirements.txt      the Python packages it needs, pinned
installer/
  build.ps1           builds dist\MASSAB-Setup-x.y.z.exe: MASSAB, its own Python 3.14 and the packages
  massab.iss          the Inno Setup script for that setup program
tests/                the tests (pytest tests); kept out of git by .gitignore
app/
  gui.py              the window
  updater.py          checks GitHub for a newer release, downloads it and runs its setup
  paths.py            where settings and the AI go: next to the code, or %LOCALAPPDATA%\MASSAB once installed
  version.py          the version, and the repository releases come from
  engine.py           the capture loop behind the window and the command line
  codereader.py       finds and reads code lines, and assembles codes
  riddle.py           finds riddle rows, tracks riddles, and talks to the AI
  today.py            today's date: answers date questions, and writes the date for the AI
  lookup.py           decides what a riddle needs, and searches online: caching, picking, the prompt's online section
  sources.py          the game's Roblox page, the wiki, Tavily and Brave
  keystore.py         keeps search provider keys in Windows Credential Manager
  overlay.py          the capture outline and the area picker
  frame.py            the title bar: MASSAB's own, with its window buttons, on Windows
  chat.py             the Chat page's model calls
  theme.py            colors, fonts and custom widgets
  setup_ai.py         downloads and checks the AI (also run by Install in the status bar)
  shortcut.py         makes the MASSAB shortcut
  data/sab_facts.md   the fact sheet
  prompts/            the AI's instructions
  fonts/              Big Shoulders Display and Martian Mono (SIL Open Font License)
  bin/, models/       the AI, once installed (not in git)
docs/                 the screenshots in this README
```

The fonts' licenses are next to them in `app\fonts\`. Text and controls use Windows' Segoe UI; Martian Mono is for data like the log and timings, and Big Shoulders for the name and the answer.

### Making a release

1. Raise `VERSION` in `app/version.py`.
2. Run `pytest tests` in the `.venv`, then `installer\build.ps1`. The build runs the tests again on the bundled Python, and needs [Inno Setup 6](https://jrsoftware.org/isinfo.php).
3. `gh release create v<version> dist\MASSAB-Setup-<version>.exe dist\MASSAB-Setup-<version>.exe.sha256`. Upload both: an update is only installed once its checksum matches. Installed copies pick it up within 6 hours, or at their next start.

## Disclaimer

MASSAB is an independent fan project. It isn't affiliated with or endorsed by Roblox Corporation, the makers of Steal a Brainrot, or any streamer. It only reads what's on your own screen and types into your own game window, and it never presses Redeem for you. Use it in line with the rules of the games and streams you watch.

## License

MASSAB is licensed under the [GNU General Public License v3.0](LICENSE). The bundled fonts are under the SIL Open Font License; see `app/fonts/`.
