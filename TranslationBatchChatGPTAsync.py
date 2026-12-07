from collections import deque
from typing import Optional

from openai import AsyncOpenAI
from pydantic import BaseModel

from AsyncUtils import batchedSerialSubscriber
from Config import chatGPTReasoningEffort, chatGPTServiceTier, realtimeChatGPTModel
from Logger import logger
from MessageBus import MessageType
from PromptLoader import PromptConfig
from TranscribedPhrase import TranslatedPhrase, TranscribedPhrase
from TranslationBatchChatGPT import generatePrompt


class TranslationBatchChatGPT:
    def __init__(self, messageBus, promptConfig: Optional[PromptConfig] = None):
        self.bus = messageBus
        self.promptConfig = promptConfig
        self.client = AsyncOpenAI(timeout=20)
        self.previousPhrases = deque(maxlen=5)
        batchedSerialSubscriber(self.bus, MessageType.SUBTITLE_CHUNK)(self.translate)

    async def translate(self, subtitleChunk):
        extraPrompts = ""
        if self.promptConfig:
            extraPrompts = self.promptConfig.asExtraContext()

        class SubtitleLineTranslated(BaseModel):
            id: str
            en: str

        class SubtitleFileTranslated(BaseModel):
            subtitleLines: list[SubtitleLineTranslated]

        translationPrompt = generatePrompt(extraPrompts, subtitleChunk, self.previousPhrases)

        try:
            response = await self.client.responses.parse(
                model=realtimeChatGPTModel,
                reasoning={"effort": chatGPTReasoningEffort},
                input=[{"role": "user", "content": translationPrompt}],
                store=False,
                service_tier=chatGPTServiceTier,
                text_format=SubtitleFileTranslated,
            )
            translatedLines = response.output_parsed.subtitleLines
        except Exception as e:
            logger.error(f"Translation request failed: {e}")
            for chunk in subtitleChunk:
                self.bus.publish(
                    MessageType.TRANSLATED_PHRASE_FINAL,
                    TranslatedPhrase(
                        text="[translation error]",
                        uuid=chunk.uuid,
                        jpText=chunk.text,
                        speaker=chunk.speaker,
                    ),
                )
            return

        pairs = list(zip(translatedLines, subtitleChunk))
        if len(translatedLines) != len(subtitleChunk):
            logger.warning(
                f"Translation line count mismatch: "
                f"got {len(translatedLines)}, expected {len(subtitleChunk)}"
            )

        for subtitleLine, subtitleChunkObj in pairs:
            enTextFinal = subtitleLine.en
            self.bus.publish(
                MessageType.TRANSLATED_PHRASE_FINAL,
                TranslatedPhrase(
                    text=enTextFinal,
                    uuid=subtitleChunkObj.uuid,
                    jpText=subtitleChunkObj.text,
                    speaker=subtitleChunkObj.speaker,
                ),
            )
            context = TranscribedPhrase(
                text=subtitleChunkObj.text,
                translatedText=enTextFinal,
            )
            self.previousPhrases.append(context)
