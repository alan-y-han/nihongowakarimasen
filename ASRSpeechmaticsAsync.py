import asyncio

from speechmatics.rt import AsyncClient, TranscriptionConfig, ServerMessageType, OperatingPoint, \
    AudioFormat, AudioEncoding

from AsyncUtils import serialSubscriber
from AudioSource import AudioSource
from Logger import logger
from MessageBus import MessageBus, MessageType
from TranscribedPhrase import AsrStatus, Word


class ASRSpeechmatics:
    def __init__(self, messageBus: MessageBus, audioSource: AudioSource):
        self.bus = messageBus
        self.audioSource = audioSource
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

                await self.runSession()

                if not self.paused and not self.stopRequested:
                    logger.warning("Speechmatics session ended unexpectedly; reconnecting in 1s")
                    await asyncio.sleep(1.0)
        finally:
            self.audioSource.stop()

    async def runSession(self):
        async with AsyncClient() as client:
            # @client.on(ServerMessageType.ADD_PARTIAL_TRANSCRIPT)
            # def onPartialTranscript(msg):
            #     print(f"Partial: {msg['metadata']['transcript']}")

            @client.on(ServerMessageType.ADD_TRANSCRIPT)
            def onFinalTranscript(msg):
                results = msg["results"]
                for result in results:
                    alternatives = result["alternatives"]
                    if not len(alternatives):
                        continue
                    # making assumption that results always come in chronological order
                    self.sessionEnd = result["end_time"]
                    word = Word(
                        start=result["start_time"] + self.timeOffset,
                        end=result["end_time"] + self.timeOffset,
                        text=result["alternatives"][0]["content"]
                    )
                    self.bus.publish(MessageType.ASR_FINAL, word)

            transcriptionConf = TranscriptionConfig(
                language="ja",
                diarization="speaker",
                max_delay=1,
                # enable_partials=True,
                operating_point=OperatingPoint.ENHANCED,  # default
                max_delay_mode="flexible"  # default
            )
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
