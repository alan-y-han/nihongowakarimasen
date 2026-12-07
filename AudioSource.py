import asyncio
from typing import Optional

import numpy as np
import pyaudio

from AudioDevices import InputDevice
from Logger import logger


class AudioSource:
    """
    Replacement for speechmatics.rt.Microphone that can be paused and shared.
    Listeners get every chunk (even while paused) as listener(data, clockSeconds).
    """

    def __init__(self, device: InputDevice, chunkSize=1024, channels=1):
        self.device = device
        self.chunkSize = chunkSize
        self.channels = channels
        self.sampleRate = device.defaultSampleRate
        self.pyaudio = None
        self.stream = None
        self.paused = False
        self.listeners = []
        self.clockSeconds = 0.0 # seconds of audio read since start, used by ReplayDetector

    def addListener(self, listener):
        self.listeners.append(listener)

    def start(self) -> bool:
        try:
            self.pyaudio = pyaudio.PyAudio()
            self.stream = self.pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sampleRate,
                input=True,
                input_device_index=self.device.index,
                frames_per_buffer=self.chunkSize,
            )
            logger.info(f"Opened <<{self.device.name}>> (index {self.device.index}, {self.sampleRate} Hz)")
            return True
        except Exception as e:
            logger.error(f"Failed to open audio device: {e}")
            self.stop()
            return False

    def stop(self):
        if self.stream is not None:
            try:
                self.stream.stop_stream()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        if self.pyaudio is not None:
            self.pyaudio.terminate()
            self.pyaudio = None

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    async def read(self, chunkSize: Optional[int] = None) -> bytes:
        # Returns b"" when stopped or paused. While paused we still read from the device
        # so its buffer doesn't overflow, and ASRSpeechmatics ends the session on b"".
        if self.stream is None:
            return b""

        data = await asyncio.to_thread(self.readBlocking, chunkSize or self.chunkSize)
        if not data:
            return b""

        self.clockSeconds += len(data) / (2 * self.channels * self.sampleRate) # 2 bytes per int16 sample

        for listener in self.listeners:
            try:
                await listener(data, self.clockSeconds)
            except Exception as e:
                logger.error(f"Audio listener error: {e}")

        if self.paused:
            return b""
        return data

    def readBlocking(self, size) -> bytes:
        if self.stream is None:
            return b""
        try:
            return self.stream.read(size, exception_on_overflow=False)
        except Exception as e:
            logger.error(f"Audio read error: {e}")
            return b""

    def readLevel(self, durationSeconds=0.05) -> float:
        # RMS level from 0.0 to 1.0 for the preflight meter. 10000 is roughly "loud speech".
        if self.stream is None:
            return 0.0
        raw = self.readBlocking(int(self.sampleRate * durationSeconds))
        if not raw:
            return 0.0
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(samples ** 2)))
        return min(1.0, rms / 10000.0)
