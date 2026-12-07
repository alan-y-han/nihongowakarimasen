import logging
from pathlib import Path

formatter = logging.Formatter(
    "%(asctime)s - %(levelname)s - %(message)s",
    # datefmt="%Y-%m-%d %H:%M:%S"
    datefmt="%H:%M:%S"
)

consoleHandler = logging.StreamHandler()
consoleHandler.setFormatter(formatter)

logger = logging.getLogger("nihongowakarimasen")
logger.setLevel(logging.INFO)
logger.addHandler(consoleHandler)


def enableFileLogging(logDir="logs"):
    # console output would draw over the subtitle window / legacy full-screen display
    Path(logDir).mkdir(parents=True, exist_ok=True)
    logPath = Path(logDir) / "app.log"

    fileHandler = logging.FileHandler(logPath, encoding="utf-8")
    fileHandler.setFormatter(formatter)
    logger.removeHandler(consoleHandler)
    logger.addHandler(fileHandler)
    logger.info(f"Logging to {logPath.resolve()}")
