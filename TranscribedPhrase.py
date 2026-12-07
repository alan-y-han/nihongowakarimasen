from dataclasses import dataclass
from typing import Optional


@dataclass
class Word:
    start: float
    end: float
    text: str
    speaker: Optional[str] = None  # Speechmatics S1/S2/... or UU
    confidence: Optional[float] = None


# TODO: get rid of Optional[] types after cleaning up old files
# and get rid of default values
@dataclass
class TranscribedPhrase:
    start: Optional[float] = None
    end: Optional[float] = None
    text: str = ""
    translatedText: str = ""
    uuid: Optional[str] = None


@dataclass
class SubtitleChunk:
    start: float
    end: float
    text: str
    uuid: str
    speaker: Optional[str] = None


@dataclass
class TranslatedPhrase:
    text: str
    uuid: str
    # When set, the display shows this Japanese with the English translation together
    jpText: Optional[str] = None
    speaker: Optional[str] = None


@dataclass
class ImprovedPhrase:
    text: str
    uuid: str
    start: float
    end: float
    speaker: Optional[str] = None


@dataclass
class AsrStatus:
    state: str  # "live" | "paused" | "reconnecting" | "replay"
    detail: str = ""


def isLabeledSpeaker(speaker: Optional[str]) -> bool:
    return bool(speaker) and speaker != "UU"


def formatWithSpeaker(text: str, speaker: Optional[str] = None) -> str:
    if isLabeledSpeaker(speaker):
        return f"{speaker}: {text}"
    return text
