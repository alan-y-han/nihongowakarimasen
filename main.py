import argparse
import os
import pickle
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from Config import fromLangCode, inputFile, outputFile, chatGPTModel
from Logger import logger
from PromptLoader import loadPromptFile
from TranslationBatchChatGPT import TranslationBatchChatGPT
from ASROpenAIWhisper import ASROpenAIWhisper
from SubtitleWriter import writeSubtitles
from TranslationPassthrough import TranslationPassthrough


def runOfflinePipeline(argv=None):
    parser = argparse.ArgumentParser(description="Offline file -> .srt subtitle generation")
    parser.add_argument("--input", "-i", help="Input audio/video file (default: path in Config.py)")
    parser.add_argument("--output", "-o", help="Output path without extension")
    parser.add_argument("--translate", action="store_true", help="Translate to English (default: Japanese only)")
    parser.add_argument("--reload-pkl", action="store_true",
                        help="Reuse the saved .pkl transcript instead of paying for Whisper again")
    parser.add_argument("--prompt-file", default=os.getenv("PROMPT_FILE") or "prompts/default.json",
                        help="JSON prompt file (whisperPrompt, context, glossary)")
    args = parser.parse_args(argv)

    inPath = args.input or inputFile
    outPath = args.output or outputFile

    # Config.py still has the example path, ask instead
    if not args.input and "pathToFolder" in inPath:
        inPath = input("Path to input audio/video file: ").strip().strip('"')
        if not inPath:
            print("No input file given.")
            return
        outPath = args.output or str(Path(inPath).with_suffix(""))

    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is required for the offline path. Set it in .env.")
        return

    try:
        promptConfig = loadPromptFile(args.prompt_file)
    except FileNotFoundError as e:
        print(e)
        return

    ### speech to text
    # save transcript to file so we don't have to waste credits re-transcribing it in the future
    pklPath = f"{outPath}.pkl"
    if args.reload_pkl and Path(pklPath).is_file():
        logger.info(f"Loading transcript from {pklPath}")
        with open(pklPath, "rb") as f:
            phrases = pickle.load(f)
    else:
        phrases = ASROpenAIWhisper().speechToText(inPath, promptConfig.whisperPrompt, fromLangCode)
        with open(pklPath, "wb") as f:
            pickle.dump(phrases, f)

    ### text to text translation
    if args.translate:
        TranslationBatchChatGPT().translate(phrases, promptConfig.asExtraContext(), chatGPTModel)
    else:
        TranslationPassthrough().translate(phrases)

    ### write output to srt
    writeSubtitles(phrases, outPath)


if __name__ == '__main__':
    runOfflinePipeline()
