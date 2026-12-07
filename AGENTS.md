# AGENTS.md

Guide for AI agents working in this repo. Read this before making changes.

## What this is

"nihongo wakarimasen" generates Japanese subtitles. One install covers both pipelines. `python run.py` asks which route to use (or take `--route` / `ROUTE` in `.env`).

| Pipeline | Entry | Speech-to-text | Optional OpenAI | Output |
|---|---|---|---|---|
| Offline (file) | `run.py --route offline` / `main.py` | OpenAI `whisper-1` (`ASROpenAIWhisper.py`), or local WhisperX (`ASRLocalWhisper.py`, CUDA) | Translate via `TranslationBatchChatGPT.py`, or passthrough | `.srt` + `.pkl` cache |
| Realtime (live) | `run.py --route realtime` / `mainAsync.py` | Speechmatics websocket (`ASRSpeechmaticsAsync.py`) | `improve` (`TranscriptImproverAsync.py`) or `translate` (`TranslationBatchChatGPTAsync.py`) | tkinter window (`SubtitleWindow.py`) or legacy full-screen `SomePrinter.py` |

End-user setup (accounts, `.env`, VB-CABLE) is in `SETUP.md`. Keep it in sync when device selection, keys, or modes change.

## Credentials (`.env`)

Copy `.env.example` → `.env`. `python-dotenv` loads it at startup (`load_dotenv()` in `run.py`, `main.py`, `mainAsync.py`). System env vars still win.

- `SPEECHMATICS_API_KEY`: realtime ASR
- `OPENAI_API_KEY`: offline Whisper; realtime `improve` / `translate`
- Settings (not prompt text): `ROUTE`, `MODE`, `AUDIO_DEVICE`, `PROMPT_FILE`, `UI`

Show-specific prompt text lives in `prompts/*.json` (`PromptLoader.py`). Shape: `name`, `context`, `improveInstructions`, `whisperPrompt`, `maxSpeakers` (optional), `glossary[{forms, correct}]`. Glossary feeds Speechmatics `additional_vocab` (kana forms → `sounds_like`) and the OpenAI improver/translator. Fixed system prompts (translator / improver instruction scaffolds) stay in Python. Realtime always loads `PROMPT_FILE` (ASR vocab + diarization); offline uses it for Whisper priming / `--translate`.

## Packaging

- `pyproject.toml` is the dependency source. Core = offline + realtime. Extra `[local]` = `torch` + `whisperx`.
- `pip install -e .` / `pip install -e .[local]`
- `requirements.txt` is just `-e .`
- CUDA torch: install from the PyTorch index before `[local]`.

## Realtime architecture

```
AudioSource --PCM--> ASRSpeechmatics --ASR_FINAL(Word+speaker)--> SubtitleChunker --SUBTITLE_CHUNK--> [Improver|Translator]
     |                        ^                |                          |                         |
     +--> ReplayDetector      | pause/resume   +--ASR_END_OF_UTTERANCE----+--(transcribe)--> Display
          (optional)          |
                              +<-- ASR_PAUSE / ASR_RESUME -- Display / ReplayDetector
```

- Pub/sub: `MessageBus.py`. Types include `IMPROVED_PHRASE`, `ASR_END_OF_UTTERANCE`, `ASR_PAUSE`, `ASR_RESUME`, `ASR_STATUS`, `REPLAY_START`, `REPLAY_END`.
- Chunker breaks on sentence punctuation, speaker change (`S1`/`S2`), and Speechmatics end-of-utterance silence. Display prefixes labeled speakers.
- Components that call `asyncio.create_task` in `__init__` (via `serialSubscriber`) **must** be constructed inside a running event loop.
- Window UI: tkinter on the main thread; asyncio pipeline in a daemon thread. `SubtitleWindow` enqueues bus events onto a `queue.Queue` and polls with `after(50)`.
- Modes:
  - `transcribe`: show raw JP (including in-progress). No OpenAI client.
  - `improve`: show only corrected JP when `IMPROVED_PHRASE` arrives (status “Correcting...” meanwhile).
  - `translate`: show JP+EN only when `TRANSLATED_PHRASE_FINAL` arrives (includes `jpText`).
- `AudioSource` replaces `speechmatics.rt.Microphone`. Pausable; fans out PCM to listeners. Device pick via `AudioDevices.py` / `Preflight.py` (level meter). Windows defaults are never changed.
- Pause closes the Speechmatics session (stops billing). Resume reconnects with a time offset.
- `TranscriptLogger` writes `transcripts/<timestamp>.jsonl` and `.srt`.
- Furigana: local `fugashi` + `unidic-lite` in `Furigana.py` (not an LLM).
- Model/tier for realtime OpenAI: `Config.realtimeChatGPTModel` / `chatGPTServiceTier` / `chatGPTReasoningEffort`.
- Logging: `Logger.enableFileLogging()` → `logs/app.log` while a UI is up. Do not `print` in the realtime path.

## Offline architecture (`main.py`)

Whisper API → optional translate/passthrough → `.srt`. Argparse: `--input`, `--translate`, `--reload-pkl`, `--prompt-file`. Placeholder `Config.py` paths trigger an interactive file prompt. Whisper priming uses `whisperPrompt` from the JSON; translation uses `asExtraContext()` (context + glossary).

## Experimental

- `--replay-detect`: `ReplayDetector.py` fingerprints PCM and publishes `REPLAY_START`/`ASR_PAUSE` when recent audio matches history, then `REPLAY_END`/`ASR_RESUME` when it diverges.

## Legacy / unused

- `TranslationChatGPT.py`, `TranslationSingleLineChatGPTAsync.py`: old translators; 3.12+ f-string syntax; unused.
- `ASROpenAIWhisperAsync.py`: stub.
- `SomePrinter.py`: kept as `--ui legacy`.
- Show packs under `prompts/` (e.g. `claris-season3.json`, `mizuki-nana.json`). `prompts/default.json` is generic.

## Conventions

- camelCase functions/vars; PascalCase filenames matching the class; `*Async.py` for bus components.
- Prefer `Logger.logger` over `print` in realtime code.
- Both pipelines spend money. Use `--mock`, `.pkl` reload, or `ASRFromSrtFile` when iterating.
