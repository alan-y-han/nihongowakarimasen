from AsyncUtils import serialSubscriber
from MessageBus import MessageType
from TranscribedPhrase import SubtitleChunk, Word, isLabeledSpeaker


class SubtitleChunker:
    def __init__(self, messageBus, promptConfig=None):
        self.bus = messageBus
        self.promptConfig = promptConfig
        self.words = []
        self.phraseId = 0

        serialSubscriber(self.bus, MessageType.ASR_FINAL)(self.onASRWord)
        serialSubscriber(self.bus, MessageType.ASR_END_OF_UTTERANCE)(self.onEndOfUtterance)

    async def onASRWord(self, word: Word):
        if self.words and self._speakerChanged(self.words[-1], word):
            self._flush()

        self.words.append(word)

        if self._endsSentence(word):
            self._flush()

    async def onEndOfUtterance(self, _data):
        self._flush()

    def _speakerChanged(self, previous: Word, current: Word) -> bool:
        if not isLabeledSpeaker(previous.speaker) or not isLabeledSpeaker(current.speaker):
            return False
        return previous.speaker != current.speaker

    def _endsSentence(self, word: Word) -> bool:
        delimiters = {"。", "？", "?"}
        return any(delimiter in word.text for delimiter in delimiters)

    def _chunkSpeaker(self):
        for word in self.words:
            if isLabeledSpeaker(word.speaker):
                return word.speaker
        return None

    def _flush(self):
        if not self.words:
            return

        text = "".join(word.text for word in self.words)
        if self.promptConfig:
            text = self.promptConfig.applyGlossary(text)

        subtitleChunk = SubtitleChunk(
            start=self.words[0].start,
            end=self.words[-1].end,
            text=text,
            uuid=str(self.phraseId),
            speaker=self._chunkSpeaker(),
        )
        self.bus.publish(MessageType.SUBTITLE_CHUNK, subtitleChunk)
        self.words = []
        self.phraseId += 1
