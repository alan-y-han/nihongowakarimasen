# nihongo wakarimasen

High quality translator for foreign language videos and audio, using Whisper and LLM translation. Geared especially towards Japanese to English translation for youtube videos, TV shows and radio, but should work for any [supported language](https://github.com/openai/whisper#available-models-and-languages).

Uses OpenAI APIs to perform speech to text transcription, and text to text translation.

Example output (for a fairly challenging radio show. Warning: loud) - ["Mizuki Nana's Smile Gang" - 1226th Meeting](https://youtu.be/n8Vh4KrpgHU)

## Installation

See **[SETUP.md](SETUP.md)** for the full novice-friendly guide (accounts, `.env`, virtual cable, realtime window).

Short version:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
# edit .env with SPEECHMATICS_API_KEY and/or OPENAI_API_KEY
python run.py
```

Optional local Whisper (CUDA): install torch from the PyTorch CUDA index, then `pip install -e .[local]`.

This project is developed using PyCharm.

## Usage

```powershell
python run.py                          # menu: realtime or offline
python run.py --route realtime         # live transcription window
python run.py --route offline -i video.mp4
```

Realtime modes: `--mode transcribe` (JP only), `improve` (OpenAI corrects JP), `translate` (JP→EN).
Offline still respects paths in `Config.py` if you do not pass `--input`.

## How it works

Subtitle generation is done in 2 stages:
1. Speech to text transcription, currently done using whisper. This can be locally or using OpenAI's API
2. Text to text translation, currently using ChatGPT thanks to its high quality translations, wide knowledge base and ability to take user-provided context to improve translation further. Larger reasoning models (e.g. gpt-5) are also able to fix some text transcript errors, given the right prompting

### Reducing costs
For whisper transcription, consider:
- If you have a powerful GPU, running locally will reduce costs but produces worse transcriptions than OpenAI's whisper

For LLM translations, consider:
- Flex mode (default: off) - this can introduce higher latency and timeouts but is 2x cheaper
- LLM model (default: gpt-5) - consider using gpt-5-mini (5x cheaper) or gpt-5-nano (25x cheaper) at cost of increased translation mistakes, less natural sounding text and losing the ability to fix transcript errors
- Reasoning effort (default: low) - consider changing to "minimal" to reduce output token usage (the highest cost driver). However, any setting below "low" seems to hinder the LLM's ability to fix transcript mistakes

## Important notes

- There will be occasional translation mistakes. Please bear this in mind during use
- There may be undiscovered bugs which cause it to endlessly loop and consume a large number of OpenAI account credits. Although this hasn't happened before, I'd suggest limiting the amount of funds in your account just to be safe