import re
from typing import List, Optional, Tuple

from fugashi import Tagger

kanjiRegex = re.compile(r"[\u4e00-\u9fff]")

tagger = None # created on first use, loading the dictionary takes a moment


def katakanaToHiragana(text: str) -> str:
    # katakana and hiragana blocks are the same layout, 0x60 apart
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def annotate(text: str) -> List[Tuple[str, Optional[str]]]:
    """
    Split Japanese text into (text, reading) pieces, where reading is hiragana furigana
    for kanji pieces and None for everything else. Kana around the kanji gets its own piece
    so the reading only sits over the kanji, e.g.
        "新しい本" -> [("新", "あたら"), ("しい", None), ("本", "ほん")]
    """
    global tagger
    if tagger is None:
        tagger = Tagger()

    parts = []
    for word in tagger(text):
        surface = word.surface
        if not kanjiRegex.search(surface):
            parts.append((surface, None))
            continue

        reading = word.feature.kana
        if not reading or reading == "*": # unknown word, no reading available
            parts.append((surface, None))
            continue
        reading = katakanaToHiragana(reading)

        # split e.g. お弁当 into prefix "お", kanji "弁当", suffix ""
        start = 0
        while not kanjiRegex.match(surface[start]):
            start += 1
        end = len(surface)
        while not kanjiRegex.match(surface[end - 1]):
            end -= 1
        prefix, kanji, suffix = surface[:start], surface[start:end], surface[end:]

        # remove the kana parts from the reading so only the kanji's reading is left
        if prefix and reading.startswith(katakanaToHiragana(prefix)):
            reading = reading[len(prefix):]
        if suffix and reading.endswith(katakanaToHiragana(suffix)):
            reading = reading[:-len(suffix)]

        if prefix:
            parts.append((prefix, None))
        parts.append((kanji, reading or None))
        if suffix:
            parts.append((suffix, None))

    return parts
