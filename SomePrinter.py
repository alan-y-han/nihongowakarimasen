import asyncio
import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional

from rich.live import Live
from rich.panel import Panel

from AsyncUtils import serialSubscriber
from MessageBus import MessageType
from TranscribedPhrase import AsrStatus, formatWithSpeaker


@dataclass
class TranslatedLine:
    jpText: str
    uuid: str
    enTextDelta: str = ""
    enTextFinal: Optional[str] = None


class SomePrinter:
    """Legacy full-screen rich terminal display (--ui legacy)."""

    def __init__(self, messageBus, mode: str = "translate"):
        self.bus = messageBus
        self.mode = mode
        self.messageHistory = OrderedDict()
        self.maxHistorySize = 25
        self.latestJpTextDelta = ""
        self.statusText = ""
        self.renderEvent = asyncio.Event()

        if mode == "transcribe":
            serialSubscriber(self.bus, MessageType.ASR_FINAL)(self.onUntranslatedDelta)
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onUntranslatedFinal)
        elif mode == "improve":
            serialSubscriber(self.bus, MessageType.IMPROVED_PHRASE)(self.onImproved)
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onBusy)
        else:
            serialSubscriber(self.bus, MessageType.TRANSLATED_PHRASE_DELTA)(self.onTranslatedDelta)
            serialSubscriber(self.bus, MessageType.TRANSLATED_PHRASE_FINAL)(self.onTranslatedFinal)
            serialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.onBusy)

        serialSubscriber(self.bus, MessageType.ASR_STATUS)(self.onStatus)
        logging.getLogger("httpx").setLevel(logging.WARNING)

    async def onUntranslatedDelta(self, data):
        self.latestJpTextDelta += data.text
        self.renderEvent.set()

    async def onUntranslatedFinal(self, data):
        newLine = TranslatedLine(jpText=formatWithSpeaker(data.text, data.speaker), uuid=data.uuid)
        self.messageHistory[data.uuid] = newLine
        if len(self.messageHistory) > self.maxHistorySize:
            self.messageHistory.popitem(last=False)
        self.renderEvent.set()
        self.latestJpTextDelta = ""

    async def onBusy(self, _data):
        self.statusText = "Correcting..." if self.mode == "improve" else "Translating..."
        self.renderEvent.set()

    async def onImproved(self, data):
        newLine = TranslatedLine(jpText=formatWithSpeaker(data.text, data.speaker), uuid=data.uuid)
        self.messageHistory[data.uuid] = newLine
        if len(self.messageHistory) > self.maxHistorySize:
            self.messageHistory.popitem(last=False)
        self.statusText = ""
        self.renderEvent.set()

    async def onTranslatedDelta(self, data):
        if data.uuid in self.messageHistory:
            self.messageHistory[data.uuid].enTextDelta += data.text
        self.renderEvent.set()

    async def onTranslatedFinal(self, data):
        jp = formatWithSpeaker(data.jpText or "", data.speaker)
        if data.uuid not in self.messageHistory:
            self.messageHistory[data.uuid] = TranslatedLine(jpText=jp, uuid=data.uuid)
            if len(self.messageHistory) > self.maxHistorySize:
                self.messageHistory.popitem(last=False)
        else:
            if jp:
                self.messageHistory[data.uuid].jpText = jp
        self.messageHistory[data.uuid].enTextFinal = data.text
        self.statusText = ""
        self.renderEvent.set()

    async def onStatus(self, data: AsrStatus):
        self.statusText = data.state
        self.renderEvent.set()

    def render(self):
        if self.latestJpTextDelta:
            maxLength = 14
        else:
            maxLength = 15

        output = []
        if self.statusText:
            output.append(f"[{self.statusText}]")

        for uuid, msg in list(self.messageHistory.items())[-maxLength:]:
            output.append(msg.jpText)
            if self.mode == "translate":
                if msg.enTextFinal:
                    output.append(msg.enTextFinal + "\n")
                else:
                    output.append((msg.enTextDelta or "") + "\n")
            else:
                output.append("")

        if self.mode == "transcribe" and self.latestJpTextDelta:
            output.append(self.latestJpTextDelta)
            output.append("")

        return Panel("\n".join(output), title="Output (legacy)", border_style="white")

    async def run(self):
        with Live(self.render(), refresh_per_second=10, screen=True) as live:
            while True:
                await self.renderEvent.wait()
                self.renderEvent.clear()
                live.update(self.render())
