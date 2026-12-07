import argparse
import asyncio
import os
import threading

from dotenv import load_dotenv

load_dotenv()

from ASRMockAsync import ASRMock
from ASRSpeechmaticsAsync import ASRSpeechmatics
from AudioDevices import printDevices
from AudioSource import AudioSource
from Logger import enableFileLogging, logger
from MessageBus import MessageBus
from Preflight import runRealtimePreflight, requireKeys, loadPromptIfNeeded
from ReplayDetector import ReplayDetector
from SomePrinter import SomePrinter
from SubtitleChunkerAsync import SubtitleChunker
from SubtitleWindow import SubtitleWindow
from TranscriptImproverAsync import TranscriptImprover
from TranscriptLogger import TranscriptLogger
from TranslationBatchChatGPTAsync import TranslationBatchChatGPT


def parseArgs(args):
    parser = argparse.ArgumentParser(description="Realtime Japanese transcription")
    parser.add_argument("--mode", choices=["transcribe", "improve", "translate"], default=os.getenv("MODE") or "transcribe")
    parser.add_argument("--ui", choices=["window", "legacy"], default=os.getenv("UI") or "window")
    parser.add_argument("--device", default=os.getenv("AUDIO_DEVICE") or None, help="Input device index or name substring")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--skip-check", action="store_true", help="Skip the audio level check at startup")
    parser.add_argument("--prompt-file", default=os.getenv("PROMPT_FILE") or "prompts/default.json")
    parser.add_argument("--mock", action="store_true", help="Use ASRMock instead of Speechmatics (legacy UI)")
    parser.add_argument("--replay-detect", action="store_true", help="Experimental: pause ASR when rewound audio is detected")
    parser.add_argument("--no-furigana", action="store_true")
    return parser.parse_args(args)


def createPipeline(bus, args, mode, promptConfig, device):
    """
    Creates every bus component and returns the ASR. Must be called inside the running
    event loop, because the subscribers start their worker tasks in __init__.
    """
    SubtitleChunker(bus, promptConfig)
    TranscriptLogger(bus, mode)
    if mode == "improve":
        TranscriptImprover(bus, promptConfig)
    elif mode == "translate":
        TranslationBatchChatGPT(bus, promptConfig)

    if args.mock:
        return ASRMock(bus)

    audioSource = AudioSource(device)
    if args.replay_detect:
        detector = ReplayDetector(bus, sampleRate=audioSource.sampleRate)
        audioSource.addListener(detector.onAudio)
    return ASRSpeechmatics(bus, audioSource, promptConfig)


async def runLegacy(args, promptConfig, device):
    bus = MessageBus()
    asr = createPipeline(bus, args, args.mode, promptConfig, device)
    printer = SomePrinter(bus, mode=args.mode)
    await asyncio.gather(asr.run(), printer.run())


def runWindow(args, promptConfig, device):
    # tkinter has to own the main thread, so the asyncio pipeline runs in a background thread.
    # The window talks to it with loop.call_soon_threadsafe and reads events from a queue.
    bus = MessageBus()
    loop = asyncio.new_event_loop()
    asr = None

    # created first so it's subscribed before the pipeline publishes anything
    window = SubtitleWindow(bus, mode=args.mode, showFurigana=not args.no_furigana, eventLoop=loop)

    async def startPipeline():
        nonlocal asr
        asr = createPipeline(bus, args, args.mode, promptConfig, device)
        await asr.run()

    def runLoop():
        try:
            loop.run_until_complete(startPipeline())
        except Exception as e:
            logger.error(f"ASR pipeline error: {e}")

    thread = threading.Thread(target=runLoop, daemon=True)
    thread.start()

    window.run()

    # window closed
    if asr is not None:
        asr.requestStop()
    thread.join(timeout=5)


def runRealtime(argv=None):
    args = parseArgs(argv)

    if args.list_devices:
        printDevices()
        return

    if args.mock:
        requireKeys(args.mode, needSpeechmatics=False)
        promptConfig = loadPromptIfNeeded(args.mode, args.prompt_file)
        device = None
        args.ui = "legacy"
    else:
        device, promptConfig = runRealtimePreflight(args.mode, args.device, args.prompt_file, args.skip_check)

    enableFileLogging()
    if args.ui == "legacy":
        asyncio.run(runLegacy(args, promptConfig, device))
    else:
        runWindow(args, promptConfig, device)


if __name__ == '__main__':
    runRealtime()
