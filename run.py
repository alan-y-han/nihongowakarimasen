'''
Entry point for both pipelines.

  python run.py                                     asks which route to use
  python run.py --route realtime --mode transcribe  live transcription (flags: python run.py --route realtime -h)
  python run.py --route offline --input video.mp4   file -> .srt (flags: python run.py --route offline -h)

ROUTE in .env skips the question.
'''
import os
import sys

from dotenv import load_dotenv

load_dotenv()


def askRoute():
    print("nihongo wakarimasen")
    print("  1. Realtime (live audio transcription)")
    print("  2. Offline (video/audio file -> .srt)")
    while True:
        choice = input("Choose [1/2]: ").strip()
        if choice == "1":
            return "realtime"
        if choice == "2":
            return "offline"
        print("Enter 1 or 2.")


def main():
    args = sys.argv[1:]
    route = os.getenv("ROUTE")

    if "--route" in args:
        i = args.index("--route")
        route = args[i + 1] if i + 1 < len(args) else None
        args = args[:i] + args[i + 2:]
    elif args in (["-h"], ["--help"]):
        print(__doc__)
        return
    elif "--list-devices" in args:
        route = "realtime"

    if not route:
        route = askRoute()

    # imported here so each route only loads the libraries it needs
    if route == "realtime":
        from mainAsync import runRealtime
        runRealtime(args)
    elif route == "offline":
        from main import runOfflinePipeline
        runOfflinePipeline(args)
    else:
        print(f"Unknown route: {route} (expected realtime or offline)")
        sys.exit(1)


if __name__ == '__main__':
    main()
