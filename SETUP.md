# Setup Guide: nihongo wakarimasen

This program has two routes:

1. **Realtime** – live Japanese transcription from a recording device (for example a virtual cable)
2. **Offline** – video/audio file → `.srt` subtitles

Both share one install. Configuration uses a `.env` file (not system environment variables).

---

## 1. Accounts and API keys

### Speechmatics (realtime speech-to-text)

1. Sign up at <https://www.speechmatics.com/> and open the Portal.
2. Create an API key (menu: **API Keys**).
3. **Spend:** start with **$0** and use the free monthly allowance. Check current pricing if you need more.

### OpenAI (offline Whisper, and realtime `improve` / `translate`)

1. Create a developer account at <https://platform.openai.com/> (separate from ChatGPT Plus).
2. Add about **$5** of credit under **Billing**, and turn **auto-recharge OFF**.
3. Create a secret key at <https://platform.openai.com/api-keys>.

Realtime mode `transcribe` needs **only** Speechmatics. Modes `improve` and `translate`, and the offline path, need OpenAI.

---

## 2. Install

```powershell
cd D:\Other\Subtitle_generator\nihongowakarimasen
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
```

Optional local Whisper (CUDA GPU):

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu121
pip install -e .[local]
```

Offline file reading also needs **ffmpeg** on your PATH.

---

## 3. Configure `.env`

```powershell
copy .env.example .env
```

Edit `.env`:

```
SPEECHMATICS_API_KEY=your-speechmatics-key
OPENAI_API_KEY=sk-your-openai-key

ROUTE=
MODE=transcribe
AUDIO_DEVICE=CABLE Output
PROMPT_FILE=prompts/default.json
UI=window
```

| Variable | Purpose |
|---|---|
| `ROUTE` | `realtime` or `offline` (empty = ask at startup) |
| `MODE` | `transcribe` (JP only), `improve` (OpenAI corrects JP), `translate` (JP→EN) |
| `AUDIO_DEVICE` | Device index or name substring (empty = ask) |
| `PROMPT_FILE` | Path to a JSON show pack (context, glossary, optional `maxSpeakers`, Whisper priming). Glossary also biases Speechmatics. **Not** the fixed system prompts |
| `UI` | `window` (tkinter) or `legacy` (full-screen terminal) |

Show-specific wording lives in `prompts/*.json` (`default.json` is generic; packs like `claris-season3.json` are examples). Realtime always loads the pack (Speechmatics custom vocabulary + optional `maxSpeakers`); `improve`/`translate` and offline Whisper + `--translate` also use context/glossary.

---

## 4. Virtual cable (capture only one app, e.g. Chrome)

The goal is: **only** the stream you care about goes into the cable (and into this program). Discord, games, system sounds, and other browsers keep playing on your normal headphones and are **not** transcribed.

### 4.1 Install the cable (once)

1. Download **VB-Audio Virtual Cable** from <https://vb-audio.com/Cable/>.
2. Extract the zip, right-click **`VBCABLE_Setup_x64.exe`** → **Run as administrator** → **Install Driver**.
3. Reboot.

After reboot you have two new devices:

- **CABLE Input** – a fake speaker. Apps send sound *into* the cable here.
- **CABLE Output** – a fake microphone. This program listens *here*.

Installing the cable does not change your defaults by itself. If sound goes silent after reboot, open the Sound control panel (`mmsys.cpl`) and set your normal speakers/headphones back as the default playback device.

### 4.2 Protect Discord and other voice apps (once)

In Discord (and Zoom, Teams, games with voice chat, etc.):

1. Open **User Settings → Voice & Video**.
2. Set **Input Device** to your **real microphone by name** (not “Default”).
3. Set **Output Device** to your **real headphones/speakers by name** (not “Default”).

Pinned apps ignore Windows defaults, so they stay usable while the cable is in use.

### 4.3 Send only one app into the cable (each session)

Windows can route **per app**, not per browser tab or window. All Chrome windows/tabs share one setting.

**Recommended pattern:** use **one browser only for the Japanese stream** (for example Chrome for YouTube/Twitch), and keep everything else in another browser or app so Discord/notifications never enter the cable.

1. Start the app you want to capture (e.g. **Chrome**) and **start playing audio**. Windows only lists apps that are currently making sound.
2. Open **Settings → System → Sound**.
3. Scroll to **Advanced** and open **Volume mixer** / **App volume and device preferences** (wording varies by Windows 10/11 build).
4. Find **Google Chrome** (or Firefox, Edge, VLC, etc.) in the app list.
5. Change that app’s **Output** from “Default” to **CABLE Input (VB-Audio Virtual Cable)**.
6. Leave every other app on **Default** (or your real headphones). Those apps will not be transcribed.

You will stop hearing Chrome until you finish step 4.4. That is expected.

To stop capturing later: set that app’s Output back to **Default**, or close the app.

### 4.4 Still hear the app while it goes into the cable (once)

1. Press **Windows key + R**, type **`mmsys.cpl`**, Enter.
2. **Recording** tab → right-click **CABLE Output** → **Properties**.
3. **Listen** tab → tick **Listen to this device**.
4. Under **Playback through this device**, pick your **real headphones/speakers by name** (not “Default Playback Device”).
5. Click **OK**.

The app’s audio now goes: app → CABLE Input → CABLE Output → (this program) **and** your headphones. There is a tiny delay; usually not noticeable. This Listen setting can stay on permanently.

### 4.5 Tell this program which device to use

You do **not** need to make CABLE Output the Windows default recording device.

`--list-devices` will show **CABLE Output** several times (MME, DirectSound, WASAPI, sometimes WDM-KS). That is the **same** cable under different Windows audio APIs — not three separate installs.

Pick any of these:

- **`CABLE Output` … (Windows WASAPI)** – preferred (often 48000 Hz)
- **`CABLE Output` … (MME)** with `[default]` – fine; this is what `AUDIO_DEVICE=CABLE Output` auto-selects
- **`CABLE Output` … (Windows DirectSound)** – also fine

Skip: `Microsoft Sound Mapper`, `Primary Sound Capture Driver`, your real mic, Steam devices, and **`VB-Audio Point` / WDM-KS** entries (low-level duplicates; flaky for this use).

Either:

- set `AUDIO_DEVICE=CABLE Output` in `.env` (picks the default match automatically), or
- pass `--device 32` (exact index from your list — use yours, not this example), or
- leave it empty and choose **CABLE Output (WASAPI)** from the startup menu.

---

## 5. Run

```powershell
.\.venv\Scripts\Activate.ps1
python run.py
```

Or skip the menu:

```powershell
python run.py --route realtime --mode transcribe
python run.py --route realtime --list-devices
python run.py --route realtime --device "CABLE Output" --skip-check
python run.py --route offline --input "C:\path\to\video.mp4"
python run.py --route offline --input "C:\path\to\video.mp4" --translate --prompt-file prompts/claris-season3.json
```

Realtime flags (also work with `python mainAsync.py`):

| Flag | Meaning |
|---|---|
| `--mode transcribe\|improve\|translate` | Processing mode |
| `--ui window\|legacy` | Display |
| `--device ...` | Input device |
| `--list-devices` | Print devices and exit |
| `--skip-check` | Skip the 3-second level meter |
| `--prompt-file path` | Override `PROMPT_FILE` |
| `--replay-detect` | Experimental: pause when rewound audio is detected |
| `--mock` | Fake ASR for UI testing (no Speechmatics) |
| `--no-furigana` | Disable furigana in the window |

### Window controls

- **A- / A+** – font size
- **Furigana** – toggle readings above kanji
- **Always on top**
- **Scrolling** – the window follows the newest line. Scroll up to read older lines (it stops following); click **↓ Latest** or press **End** to jump back
- **Pause / Space** – stop the Speechmatics session (no minutes billed while paused); Resume reconnects

Transcripts are saved under `transcripts/`. Logs go to `logs/app.log`.

---

## 6. Modes (realtime)

| Mode | Needs OpenAI? | What you see |
|---|---|---|
| `transcribe` | No | Live Japanese as it is recognized |
| `improve` | Yes | Line appears only after OpenAI correction (glossary/context from the JSON prompt) |
| `translate` | Yes | Line appears as Japanese + English when translation returns |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Missing `SPEECHMATICS_API_KEY` / `OPENAI_API_KEY` | Fill `.env` and restart the terminal |
| No audio on the level meter | App Output → **CABLE Input** (step 4.3); program device → **CABLE Output**; app must be playing while you open the mixer |
| Discord / other apps are being transcribed | Those apps’ Output is still on CABLE Input — set them back to Default / your headphones |
| Discord mic broken | Pin Discord’s input/output to your real devices by name (step 4.2) |
| Can’t hear the stream | Enable **Listen to this device** on CABLE Output (step 4.4) |
| Prompt file not found | Check `PROMPT_FILE` path relative to the project folder |
| Window empty in `improve` | Wait for sentence-final `。`/`？` plus the OpenAI round-trip |
