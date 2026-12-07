import asyncio
from enum import Enum


class MessageType(str, Enum):
    ASR_FINAL = "ASR_FINAL"
    ASR_END_OF_UTTERANCE = "ASR_END_OF_UTTERANCE"
    SUBTITLE_CHUNK = "SUBTITLE_CHUNK"
    IMPROVED_PHRASE = "IMPROVED_PHRASE"
    TRANSLATED_PHRASE_DELTA = "TRANSLATED_PHRASE_DELTA"
    TRANSLATED_PHRASE_FINAL = "TRANSLATED_PHRASE_FINAL"
    ASR_PAUSE = "ASR_PAUSE"
    ASR_RESUME = "ASR_RESUME"
    ASR_STATUS = "ASR_STATUS"
    REPLAY_START = "REPLAY_START"
    REPLAY_END = "REPLAY_END"

class MessageBus:
    def __init__(self):
        self.subscribers = {}

    def subscribe(self, event_type: MessageType):
        def decorator(callback):
            self.subscribers.setdefault(event_type, []).append(callback)
            return callback
        return decorator

    # must be called from the event loop thread (use loop.call_soon_threadsafe from tkinter)
    def publish(self, event_type: MessageType, data=None):
        coroutines = [callback(data) for callback in self.subscribers.get(event_type, [])]
        for cr in coroutines:
            asyncio.create_task(cr)
