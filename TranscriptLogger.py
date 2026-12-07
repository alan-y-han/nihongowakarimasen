import json
from datetime import datetime
from pathlib import Path
from typing import List

from AsyncUtils import serialSubscriber
from Logger import logger
from MessageBus import MessageType
from TranscribedPhrase import ImprovedPhrase, SubtitleChunk, TranslatedPhrase, formatWithSpeaker


class TranscriptLogger:
    def __init__(self, messageBus, mode: str, outputDir: str = "transcripts"):
        self.bus = messageBus
        self.mode = mode
        self.outputDir = Path(outputDir)
        self.outputDir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.jsonlPath = self.outputDir / f"{stamp}.jsonl"
        self.srtPath = self.outputDir / f"{stamp}.srt"
        self._lines: List[dict] = []
        self._pendingChunks = {}

        if mode == "improve":
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onChunk)
            serialSubscriber(self.bus, MessageType.IMPROVED_PHRASE)(self.onImproved)
        elif mode == "translate":
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onChunk)
            serialSubscriber(self.bus, MessageType.TRANSLATED_PHRASE_FINAL)(self.onTranslated)
        else:
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onTranscribeFinal)

        logger.info(f"Transcript log: {self.jsonlPath}")

    async def onChunk(self, chunk: SubtitleChunk):
        self._pendingChunks[chunk.uuid] = chunk

    async def onTranscribeFinal(self, chunk: SubtitleChunk):
        self._append(
            {
                "uuid": chunk.uuid,
                "start": chunk.start,
                "end": chunk.end,
                "ja": chunk.text,
                "en": None,
                "speaker": chunk.speaker,
            }
        )

    async def onImproved(self, phrase: ImprovedPhrase):
        chunk = self._pendingChunks.pop(phrase.uuid, None)
        self._append(
            {
                "uuid": phrase.uuid,
                "start": phrase.start,
                "end": phrase.end,
                "ja": phrase.text,
                "en": None,
                "raw": chunk.text if chunk else None,
                "speaker": phrase.speaker,
            }
        )

    async def onTranslated(self, phrase: TranslatedPhrase):
        chunk = self._pendingChunks.pop(phrase.uuid, None)
        self._append(
            {
                "uuid": phrase.uuid,
                "start": chunk.start if chunk else None,
                "end": chunk.end if chunk else None,
                "ja": phrase.jpText or (chunk.text if chunk else ""),
                "en": phrase.text,
                "speaker": phrase.speaker or (chunk.speaker if chunk else None),
            }
        )

    def _append(self, record: dict):
        self._lines.append(record)
        with self.jsonlPath.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._rewriteSrt()

    def _rewriteSrt(self):
        blocks = []
        for i, line in enumerate(self._lines, start=1):
            start = line.get("start")
            end = line.get("end")
            if start is None or end is None:
                continue
            text = formatWithSpeaker(line.get("ja") or "", line.get("speaker"))
            if line.get("en"):
                text = f"{text}\n{line['en']}"
            blocks.append(
                f"{i}\n{_formatTs(start)} --> {_formatTs(end)}\n{text}"
            )
        self.srtPath.write_text(
            "\n\n".join(blocks) + ("\n" if blocks else ""),
            encoding="utf-8",
        )


def _formatTs(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis >= 1000:
        millis = 0
        secs += 1
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
