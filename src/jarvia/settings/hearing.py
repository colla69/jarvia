"""The `[hearing]` section: how Jarvia turns speech into text."""

import re
from dataclasses import dataclass

from jarvia.settings._checks import (
    ConfigError,
    non_empty_text,
    non_empty_texts,
    reject_unknown_keys,
)

SECTION = "hearing"

DEFAULT_MODEL = "small"
DEFAULT_LANGUAGE = "en"
DEFAULT_HINT = "Jarvia"

LANGUAGES = ("en", "de", "it", "auto")

# With a headset, any speech of the owner stops Jarvia. With a loudspeaker, the microphone
# hears Jarvia's own voice, so that only a stop word may stop it.
INTERRUPT_BY_SPEECH = "speech"
INTERRUPT_BY_STOP_WORD = "stop word"
INTERRUPT_CHOICES = (INTERRUPT_BY_SPEECH, INTERRUPT_BY_STOP_WORD)
DEFAULT_INTERRUPT = INTERRUPT_BY_SPEECH

EXAMPLE = f"""\
[hearing]
# The whisper model. A bigger one, such as "large-v3-turbo", hears better and is slower.
model = "{DEFAULT_MODEL}"
# The language you speak: "en", "de" or "it". With "auto", whisper detects it each time.
language = "{DEFAULT_LANGUAGE}"
# Names and rare words that you say, so that they are spelled right.
hints = ["{DEFAULT_HINT}"]
# How you stop Jarvia while it speaks. With "speech", you just speak; this needs a headset.
# With "stop word", only "stop" or "quiet" alone stop it; use this with a loudspeaker.
interrupt = "{DEFAULT_INTERRUPT}"
"""

# The name becomes a part of a file name and of a web address.
_MODEL_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@dataclass(frozen=True)
class HearingConfig:
    model: str
    language: str
    hints: tuple[str, ...]
    interrupt: str = DEFAULT_INTERRUPT


def from_table(table: dict) -> HearingConfig:
    reject_unknown_keys(
        table, known_keys={"model", "language", "hints", "interrupt"}, prefix="hearing."
    )
    return HearingConfig(
        model=_model(table.get("model", DEFAULT_MODEL)),
        language=_language(table.get("language", DEFAULT_LANGUAGE)),
        hints=_hints(table.get("hints", [DEFAULT_HINT])),
        interrupt=_interrupt(table.get("interrupt", DEFAULT_INTERRUPT)),
    )


def _model(setting: object) -> str:
    model = non_empty_text(setting, key="hearing.model")
    if not _MODEL_NAME_PATTERN.fullmatch(model):
        raise ConfigError("hearing.model must be the name of a whisper model, such as small")
    return model


def _language(setting: object) -> str:
    if setting not in LANGUAGES:
        choices = ", ".join(f'"{language}"' for language in LANGUAGES)
        raise ConfigError(f"hearing.language must be one of {choices}")
    return setting


def _interrupt(setting: object) -> str:
    if setting not in INTERRUPT_CHOICES:
        choices = ", ".join(f'"{choice}"' for choice in INTERRUPT_CHOICES)
        raise ConfigError(f"hearing.interrupt must be one of {choices}")
    return setting


def _hints(setting: object) -> tuple[str, ...]:
    if setting == []:
        return ()
    return non_empty_texts(setting, key="hearing.hints")
