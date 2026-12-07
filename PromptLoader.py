import json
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

    return PromptConfig(
        name=raw.get("name", promptPath.stem),
        context=raw.get("context", ""),
        improveInstructions=raw.get(
            "improveInstructions", DEFAULT_IMPROVE_INSTRUCTIONS
        ),
        whisperPrompt=raw.get("whisperPrompt", DEFAULT_WHISPER_PROMPT_JA),
        glossary=glossary,
        path=promptPath.resolve(),
    )
