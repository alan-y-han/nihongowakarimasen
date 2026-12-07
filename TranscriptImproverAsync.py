import json
from collections import deque

from openai import AsyncOpenAI
from pydantic import BaseModel

from AsyncUtils import batchedSerialSubscriber
from Config import chatGPTReasoningEffort, chatGPTServiceTier, realtimeChatGPTModel
from Logger import logger
from MessageBus import MessageType
from PromptLoader import PromptConfig
from TranscribedPhrase import ImprovedPhrase, isLabeledSpeaker


class SubtitleLineImproved(BaseModel):
    id: str
    ja: str

class SubtitleFileImproved(BaseModel):
    subtitleLines: list[SubtitleLineImproved]


class TranscriptImprover:
    """
    --mode improve: sends finished Speechmatics lines to OpenAI to fix recognition mistakes
    (names, glossary terms) and publishes IMPROVED_PHRASE. Never translates.
    """

    def __init__(self, messageBus, promptConfig: PromptConfig):
        self.bus = messageBus
        self.promptConfig = promptConfig
        self.client = AsyncOpenAI(timeout=20)
        self.previousLines = deque(maxlen=5) # corrected text, given to the model as context
        batchedSerialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.improve)

    def _linePayload(self, index, text, speaker=None):
        payload = {"id": index, "ja": text}
        if isLabeledSpeaker(speaker):
            payload["speaker"] = speaker
        return payload

    def generatePrompt(self, subtitleChunks):
        memory = [
            self._linePayload(i, text, speaker)
            for i, (text, speaker) in enumerate(self.previousLines, start=1)
        ]
        target = [
            self._linePayload(i, chunk.text, chunk.speaker)
            for i, chunk in enumerate(subtitleChunks, start=len(memory) + 1)
        ]
        glossary = self.promptConfig.glossaryText()

        return (
            "You correct Japanese speech-recognition transcripts.\n"
            "Rules:\n"
            "- Output corrected Japanese only. Do not translate.\n"
            "- Keep strict 1:1 alignment with IDs. Do not merge, split, omit, or add lines.\n"
            "- Each TARGET line is already one speaker turn. Never merge speakers or invent a second speaker.\n"
            "- Keep the original wording unless you are confident a glossary match or clear recognition error applies.\n"
            "- If a line looks like overlapping crosstalk or is incoherent, leave it unchanged. "
            "Do not rewrite it into a clean grammatical sentence nobody said.\n"
            "- If unsure, leave the line unchanged.\n"
            "- When speaker labels are present, keep naming consistent with MEMORY for that speaker.\n\n"
            f"Show / scene context:\n{self.promptConfig.context}\n\n"
            f"Extra instructions:\n{self.promptConfig.improveInstructions}\n\n"
            + (f"Glossary (prefer these spellings):\n{glossary}\n\n" if glossary else "")
            + f"MEMORY (previous lines, do not output again):\n{json.dumps(memory, ensure_ascii=False, indent=2)}\n\n"
            f"TARGET (correct these):\n{json.dumps(target, ensure_ascii=False, indent=2)}\n"
        )

    async def improve(self, subtitleChunks):
        correctedTexts = [chunk.text for chunk in subtitleChunks] # fall back to the raw text on any failure
        try:
            response = await self.client.responses.parse(
                model=realtimeChatGPTModel,
                reasoning={"effort": chatGPTReasoningEffort},
                input=[{"role": "user", "content": self.generatePrompt(subtitleChunks)}],
                store=False,
                service_tier=chatGPTServiceTier,
                text_format=SubtitleFileImproved
            )
            improvedLines = response.output_parsed.subtitleLines
            if len(improvedLines) == len(subtitleChunks):
                correctedTexts = [line.ja.strip() or chunk.text for line, chunk in zip(improvedLines, subtitleChunks)]
            else:
                logger.warning(f"Improve returned {len(improvedLines)} lines, expected {len(subtitleChunks)}; using raw text")
        except Exception as e:
            logger.error(f"Improve request failed, using raw text: {e}")

        for chunk, text in zip(subtitleChunks, correctedTexts):
            self.bus.publish(
                MessageType.IMPROVED_PHRASE,
                ImprovedPhrase(
                    text=text,
                    uuid=chunk.uuid,
                    start=chunk.start,
                    end=chunk.end,
                    speaker=chunk.speaker,
                ),
            )
            self.previousLines.append((text, chunk.speaker))
