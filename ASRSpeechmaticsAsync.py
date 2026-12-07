import asyncio
from typing import Optional

from speechmatics.rt import AsyncClient, TranscriptionConfig, ServerMessageType, Model, \
    AudioFormat, AudioEncoding, SpeakerDiarizationConfig, ConversationConfig

from AsyncUtils import serialSubscriber
from AudioSource import AudioSource
from Logger import logger
from MessageBus import MessageBus, MessageType
from PromptLoader import PromptConfig
from TranscribedPhrase import AsrStatus, Word

# Captioning balance: Speechmatics recommends ~2s (about 1% behind batch).
CAPTION_MAX_DELAY = 2.0
# Silence after which Speechmatics emits EndOfUtterance so the chunker can flush.
END_OF_UTTERANCE_SILENCE = 0.6
# The SDK waits only 5s for RecognitionStarted; Speechmatics documents up to 15s
# of startup delay when additional_vocab is set.
RECOGNITION_START_TIMEOUT = 20.0
RECONNECT_DELAY = 2.0


class PatientAsyncClient(AsyncClient):
    async def _wait_recognition_started(self, timeout: float = 5.0) -> None:
        await super()._wait_recognition_started(timeout=RECOGNITION_START_TIMEOUT)


class ASRSpeechmatics:
    def __init__(
        self,
        messageBus: MessageBus,
        audioSource: AudioSource,
        promptConfig: Optional[PromptConfig] = None,
    ):
        self.bus = messageBus
        self.audioSource = audioSource
        self.promptConfig = promptConfig
        self.paused = False
        self.stopRequested = False
        # Each Speechmatics session restarts timestamps at 0, so we add on the length
        # of all previous sessions to keep transcript timestamps continuous across pauses
        self.timeOffset = 0.0
        self.sessionEnd = 0.0

        serialSubscriber(self.bus, MessageType.ASR_PAUSE)(self.onPause)
        serialSubscriber(self.bus, MessageType.ASR_RESUME)(self.onResume)

    async def onPause(self, _data):
        if self.paused:
            return
        # the session loop gets b"" from the audio source and closes the session, which stops billing
        self.paused = True
        self.audioSource.pause()
        self.bus.publish(MessageType.ASR_STATUS, AsrStatus("paused"))

    async def onResume(self, _data):
        if not self.paused:
            return
        self.paused = False
        self.audioSource.resume()
        self.bus.publish(MessageType.ASR_STATUS, AsrStatus("reconnecting"))

    def requestStop(self):
        self.stopRequested = True

    def buildTranscriptionConfig(self) -> TranscriptionConfig:
        diarizationKwargs = {"prefer_current_speaker": True}
        if self.promptConfig and self.promptConfig.maxSpeakers is not None:
            diarizationKwargs["max_speakers"] = self.promptConfig.maxSpeakers

        additionalVocab = None
        if self.promptConfig:
            vocab = self.promptConfig.asAdditionalVocab()
            if vocab:
                additionalVocab = vocab
                logger.info(f"Speechmatics additional_vocab: {len(vocab)} terms from prompt pack")

        return TranscriptionConfig(
            language="ja",
            diarization="speaker",
            model=Model.ENHANCED,
            max_delay=CAPTION_MAX_DELAY,
            max_delay_mode="flexible",
            additional_vocab=additionalVocab,
            speaker_diarization_config=SpeakerDiarizationConfig(**diarizationKwargs),
            conversation_config=ConversationConfig(
                end_of_utterance_silence_trigger=END_OF_UTTERANCE_SILENCE
            ),
        )

    async def run(self):
        if not self.audioSource.start():
            logger.error("could not open audio source")
            return

        try:
            while not self.stopRequested:
                if self.paused:
                    # keep draining the device while paused
                    await self.audioSource.read()
                    continue

                try:
                    await self.runSession()
                except Exception as e:
                    logger.error(f"Speechmatics session failed: {type(e).__name__}: {e}")

                if not self.paused and not self.stopRequested:
                    logger.warning(f"Speechmatics session ended unexpectedly; reconnecting in {RECONNECT_DELAY:.0f}s")
                    self.bus.publish(MessageType.ASR_STATUS, AsrStatus("reconnecting"))
                    await asyncio.sleep(RECONNECT_DELAY)
        finally:
            self.audioSource.stop()

    async def runSession(self):
        async with PatientAsyncClient() as client:
            @client.on(ServerMessageType.ADD_TRANSCRIPT)
            def onFinalTranscript(msg):
                results = msg["results"]
                for result in results:
                    alternatives = result["alternatives"]
                    if not len(alternatives):
                        continue
                    alt = alternatives[0]
                    # making assumption that results always come in chronological order
                    self.sessionEnd = result["end_time"]
                    word = Word(
                        start=result["start_time"] + self.timeOffset,
                        end=result["end_time"] + self.timeOffset,
                        text=alt["content"],
                        speaker=alt.get("speaker"),
                        confidence=alt.get("confidence"),
                    )
                    self.bus.publish(MessageType.ASR_FINAL, word)

            @client.on(ServerMessageType.END_OF_UTTERANCE)
            def onEndOfUtterance(_msg):
                self.bus.publish(MessageType.ASR_END_OF_UTTERANCE, None)

            transcriptionConf = self.buildTranscriptionConfig()
            audioFormat = AudioFormat(
                encoding=AudioEncoding.PCM_S16LE,
                sample_rate=self.audioSource.sampleRate,
                chunk_size=self.audioSource.chunkSize
            )

            await client.start_session(transcription_config=transcriptionConf, audio_format=audioFormat)
            self.bus.publish(MessageType.ASR_STATUS, AsrStatus("live"))
            logger.info(f"Speechmatics session started on <<{self.audioSource.device.name}>>")

            try:
                while not self.stopRequested:
                    frame = await self.audioSource.read()
                    if not frame:
                        break
                    await client.send_audio(frame)
            finally:
                self.timeOffset += self.sessionEnd
                self.sessionEnd = 0.0
                try:
                    await client.stop_session()
                except Exception as e:
                    logger.warning(f"stop_session failed: {e}")
                logger.info("Speechmatics session stopped")
