from collections import deque
from typing import List, Tuple

import numpy as np

from Logger import logger
from MessageBus import MessageBus, MessageType

'''
Experimental (--replay-detect): notice when the incoming audio is something we've already heard
(e.g. the user rewound the video) and pause Speechmatics so we don't pay to transcribe it twice.

How it works
- Audio is cut into ~12ms frames, and each frame is reduced to a 32 bit "fingerprint".
  Bit i is set if frequency band i is louder than band i+1. This survives volume changes.
- We keep the last couple of minutes of fingerprints as history.
- Live: if the last ~3s of fingerprints closely matches somewhere older in history, it's a replay,
  so publish REPLAY_START + ASR_PAUSE.
- Replay: once the audio stops matching for ~1s, it's new content again, so publish REPLAY_END + ASR_RESUME.
'''

frameSeconds = 0.012
similarityToStartReplay = 0.72 # fraction of matching fingerprint bits (random audio is ~0.5)
similarityToStayInReplay = 0.72 * 0.85 # a bit lower so the state doesn't flicker


class ReplayDetector:
    def __init__(self, messageBus: MessageBus, sampleRate, windowSeconds=3.0, historySeconds=120.0,
                 endMismatchSeconds=1.0):
        self.bus = messageBus
        self.sampleRate = sampleRate
        self.frameSamples = max(256, int(sampleRate * frameSeconds))
        self.windowFrames = int(windowSeconds / frameSeconds)
        self.endMismatchSeconds = endMismatchSeconds

        self.history = deque(maxlen=int(historySeconds / frameSeconds)) # (clockSeconds, fingerprint)
        self.leftoverSamples = np.zeros(0, dtype=np.float32) # partial frame from the previous chunk
        self.inReplay = False
        self.mismatchSeconds = 0.0

    async def onAudio(self, data: bytes, clock: float):
        newCodes = self.fingerprintChunk(data, clock)
        if not newCodes:
            return

        if self.inReplay:
            self.checkReplayEnded(newCodes)
        else:
            self.history.extend(newCodes)
            self.checkReplayStarted()

    def fingerprintChunk(self, data: bytes, clock: float) -> List[Tuple[float, int]]:
        samples = np.concatenate([self.leftoverSamples, np.frombuffer(data, dtype=np.int16).astype(np.float32)])
        codes = []
        offset = 0
        while offset + self.frameSamples <= len(samples):
            # clock is the time at the end of this chunk, work back to the end of this frame
            frameEndClock = clock - (len(samples) - offset - self.frameSamples) / self.sampleRate
            codes.append((frameEndClock, fingerprintFrame(samples[offset:offset + self.frameSamples])))
            offset += self.frameSamples
        self.leftoverSamples = samples[offset:]
        return codes

    def checkReplayStarted(self):
        if len(self.history) < self.windowFrames * 2:
            return

        history = list(self.history)
        recent = [code for _, code in history[-self.windowFrames:]]
        older = history[:-self.windowFrames]

        bestScore, bestClock = 0.0, 0.0
        # checking every alignment is too slow in pure python.
        # TODO: this can miss exact repeats when the alignment never lands on a step
        # (e.g. the window moves 4 frames per chunk and starts on an odd index)
        step = max(1, self.windowFrames // 8)
        for start in range(0, len(older) - len(recent) + 1, step):
            score = similarity(recent, [code for _, code in older[start:start + len(recent)]])
            if score > bestScore:
                bestScore, bestClock = score, older[start][0]

        if bestScore >= similarityToStartReplay:
            self.inReplay = True
            self.mismatchSeconds = 0.0
            logger.info(f"Replay detected (score {bestScore:.2f}, matches audio from {bestClock:.1f}s); pausing ASR")
            self.bus.publish(MessageType.REPLAY_START, bestClock)
            self.bus.publish(MessageType.ASR_PAUSE)

    def checkReplayEnded(self, newCodes):
        needle = [code for _, code in newCodes]
        history = list(self.history)
        # TODO: only compares against the newest history, should follow the matched position instead
        bestScore = 0.0
        for start in range(max(0, len(history) - len(needle) * 3), len(history) - len(needle) + 1):
            bestScore = max(bestScore, similarity(needle, [code for _, code in history[start:start + len(needle)]]))

        if bestScore < similarityToStayInReplay:
            self.mismatchSeconds += len(newCodes) * self.frameSamples / self.sampleRate
        else:
            self.mismatchSeconds = 0.0

        if self.mismatchSeconds >= self.endMismatchSeconds:
            self.inReplay = False
            self.mismatchSeconds = 0.0
            self.history.extend(newCodes)
            logger.info("Replay ended; resuming Speechmatics")
            self.bus.publish(MessageType.REPLAY_END)
            self.bus.publish(MessageType.ASR_RESUME)


def fingerprintFrame(frame: np.ndarray) -> int:
    spectrum = np.abs(np.fft.rfft(frame * np.hanning(len(frame))))
    bandEnergies = [band.mean() for band in np.array_split(spectrum[1:], 33)]
    code = 0
    for i in range(32):
        if bandEnergies[i] > bandEnergies[i + 1]:
            code |= 1 << i
    return code


def similarity(a: List[int], b: List[int]) -> float:
    """Fraction of fingerprint bits that are the same, 1.0 = identical"""
    if not a or len(a) != len(b):
        return 0.0
    differentBits = sum((x ^ y).bit_count() for x, y in zip(a, b))
    return 1.0 - differentBits / (32 * len(a))
