from typing import List

from TranscribedPhrase import TranscribedPhrase


class TranslationInterface:
    def translate(self, phrases: List[TranscribedPhrase], extraPrompts, model: str) -> None:
        pass
