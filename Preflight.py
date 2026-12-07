import os
import sys
import time

from AudioDevices import InputDevice, pickDeviceInteractive, resolveDevice
from AudioSource import AudioSource
from Logger import logger
from PromptLoader import loadPromptFile

silenceThreshold = 0.02 # peak level below this counts as "no audio"


def requireKeys(mode, needSpeechmatics=True):
    missing = []
    if needSpeechmatics and not os.getenv("SPEECHMATICS_API_KEY"):
        missing.append("SPEECHMATICS_API_KEY")
    if mode in ("improve", "translate") and not os.getenv("OPENAI_API_KEY"):
        missing.append("OPENAI_API_KEY")
    if missing:
        print(f"Missing required key(s): {', '.join(missing)}")
        print("Set them in .env (copy from .env.example) or as environment variables.")
        sys.exit(1)


def loadPromptIfNeeded(_mode, promptFile):
    # Always load: realtime ASR uses glossary as Speechmatics additional_vocab and
    # maxSpeakers for diarization; improve/translate also use context + glossary.
    try:
        config = loadPromptFile(promptFile)
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    logger.info(f"Loaded prompt file: {config.path} ({config.name})")
    return config


def askRetry() -> str:
    """Returns "retry", "pick" or "continue"."""
    choice = input("[R]etry, [P]ick another device, [C]ontinue anyway? ").strip().lower()
    if choice.startswith("p"):
        return "pick"
    if choice.startswith("c"):
        return "continue"
    return "retry"


def measurePeakLevel(source: AudioSource, durationSeconds) -> float:
    peak = 0.0
    barWidth = 40
    start = time.time()
    while time.time() - start < durationSeconds:
        level = source.readLevel()
        peak = max(peak, level)
        filled = int(level * barWidth)
        print(f"\r  [{'#' * filled}{'-' * (barWidth - filled)}] {level:5.1%}   ", end="", flush=True)
    print()
    return peak


def runLevelCheck(device: InputDevice, durationSeconds=3.0) -> InputDevice:
    """Listen to the device for a few seconds with a level meter so the user can confirm audio is arriving."""
    while True:
        source = AudioSource(device)
        if source.start():
            print(f"\nListening to <<{device.name}>> for {durationSeconds:.0f}s. Play audio into this device now.")
            try:
                peak = measurePeakLevel(source, durationSeconds)
            finally:
                source.stop()

            if peak >= silenceThreshold:
                print(f"Audio OK (peak {peak:.0%}).")
                return device

            print("WARNING: Almost no audio detected.\n"
                  "  - Is the app routed to CABLE Input (or this device) and playing?\n"
                  "  - Did you pick CABLE Output as the recording device?")
        else:
            print(f"Could not open device: {device.name}")

        choice = askRetry()
        if choice == "pick":
            device = pickDeviceInteractive()
        elif choice == "continue":
            return device


def runRealtimePreflight(mode, deviceSpec, promptFile, skipCheck=False):
    """Runs before connecting to anything paid. Returns (device, promptConfig or None)."""
    requireKeys(mode)
    promptConfig = loadPromptIfNeeded(mode, promptFile)

    if deviceSpec:
        try:
            device = resolveDevice(deviceSpec)
        except ValueError as e:
            print(e)
            sys.exit(1)
    else:
        device = pickDeviceInteractive()

    if not skipCheck:
        device = runLevelCheck(device)
    return device, promptConfig
