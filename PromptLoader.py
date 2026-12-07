import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

# Fixed defaults (not show-specific). JSON may override.
DEFAULT_IMPROVE_INSTRUCTIONS = (
    "Fix speech-recognition mistakes only. Do not translate. "
    "Keep one line in, one line out. Keep the original wording unless you are confident."
)

# Whisper API priming text when a prompt JSON omits whisperPrompt.
DEFAULT_WHISPER_PROMPT_JA = (
    "みなさん、おはようございます！今日もラジオを聴いてくれてありがとうございます。"
    "今日の天気は晴れ、気持ちのいい一日になりそうですね。"
    "リスナーさんから「最近おすすめの本はありますか？」という質問が届いています。"
)

# Speechmatics Japanese sounds_like only accepts full-width hiragana/katakana.
_KANA_RE = re.compile(r"^[\u3040-\u309F\u30A0-\u30FFー]+$")


@dataclass
class GlossaryEntry:
    forms: List[str]
    correct: str


@dataclass
class PromptConfig:
    name: str = ""
    context: str = ""
    improveInstructions: str = DEFAULT_IMPROVE_INSTRUCTIONS
    whisperPrompt: str = DEFAULT_WHISPER_PROMPT_JA
    glossary: List[GlossaryEntry] = field(default_factory=list)
    maxSpeakers: Optional[int] = None
    path: Optional[Path] = None

    def glossaryText(self) -> str:
        if not self.glossary:
            return ""
        lines = []
        for entry in self.glossary:
            forms = " / ".join(entry.forms)
            lines.append(f"- {forms} -> {entry.correct}")
        return "\n".join(lines)

    def asExtraContext(self) -> str:
        """Show context + glossary for translation / improve prompts."""
        parts = []
        if self.context:
            parts.append(self.context)
        glossary = self.glossaryText()
        if glossary:
            parts.append("Glossary (prefer these spellings):\n" + glossary)
        return "\n\n".join(parts)

    def applyGlossary(self, text: str) -> str:
        """Literal replacement of glossary forms with the correct spelling, longest form first."""
        replacements = [
            (form, entry.correct)
            for entry in self.glossary
            for form in entry.forms
            if form and form != entry.correct
        ]
        for form, correct in sorted(replacements, key=lambda pair: len(pair[0]), reverse=True):
            text = text.replace(form, correct)
        return text

    def asAdditionalVocab(self) -> list:
        """Speechmatics additional_vocab from glossary. Keep the list short (show pack only)."""
        vocab = []
        for entry in self.glossary:
            item = {"content": entry.correct}
            soundsLike = [form for form in entry.forms if _KANA_RE.match(form)]
            if soundsLike:
                item["sounds_like"] = soundsLike
            vocab.append(item)
        return vocab


def loadPromptFile(path: str) -> PromptConfig:
    promptPath = Path(path)
    if not promptPath.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {promptPath.resolve()}\n"
            f"Copy prompts/default.json or set PROMPT_FILE in .env to an existing file."
        )

    with promptPath.open(encoding="utf-8") as f:
        raw = json.load(f)

    glossary = [
        GlossaryEntry(forms=list(entry.get("forms", [])), correct=entry["correct"])
        for entry in raw.get("glossary", [])
        if "correct" in entry
    ]

    maxSpeakers = raw.get("maxSpeakers")
    if maxSpeakers is not None:
        maxSpeakers = int(maxSpeakers)

    return PromptConfig(
        name=raw.get("name", promptPath.stem),
        context=raw.get("context", ""),
        improveInstructions=raw.get(
            "improveInstructions", DEFAULT_IMPROVE_INSTRUCTIONS
        ),
        whisperPrompt=raw.get("whisperPrompt", DEFAULT_WHISPER_PROMPT_JA),
        glossary=glossary,
        maxSpeakers=maxSpeakers,
        path=promptPath.resolve(),
    )
