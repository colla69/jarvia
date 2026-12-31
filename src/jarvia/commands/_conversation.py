"""The conversation that `jarvia chat` and `jarvia run` both hold."""

import contextlib
import logging
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from jarvia.abilities import plugin_folder
from jarvia.announcer import Announcer
from jarvia.character import character_prompt
from jarvia.claude_brain import ClaudeBrain
from jarvia.commands._dependencies import BrainFactory
from jarvia.config import EXAMPLE_CONFIG, EXIT_CONFIG_ERROR, Config, ConfigError, load_config
from jarvia.confirmation import record_utterance
from jarvia.conversation import run_conversation
from jarvia.github_watch import GitHubWatch
from jarvia.guard import settings_with_guard
from jarvia.helper import HelperError, ensure_helper_folder, needs_survey
from jarvia.notices import INBOX_FOLDER_NAME, NOTICE_LOG_NAME, NoticeInbox, SeveralSources
from jarvia.ports import Brain, Listener, NoticeSource, Speaker
from jarvia.settings.brain import BrainConfig
from jarvia.settings.character import CharacterConfig
from jarvia.settings.conversation import ConversationConfig
from jarvia.settings.watch import WatchConfig

EXIT_HELPER_ERROR = 2

# The brain gets this before the owner says anything. It starts the `survey` skill.
SURVEY_REQUEST = "This is the first start on this machine. Run the survey."

logger = logging.getLogger(__name__)


def create_claude_brain(config: Config) -> ClaudeBrain:
    brain = config.section(BrainConfig)
    character = config.section(CharacterConfig)
    return ClaudeBrain(
        brain.folder,
        brain.command,
        (
            "--settings",
            settings_with_guard(brain.folder),
            "--plugin-dir",
            str(plugin_folder()),
            *brain.extra_args,
        ),
        system_prompt=character_prompt(character.name, character.address),
    )


class StartFailed(Exception):
    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


def ready_config(config_path: Path) -> Config:
    """Load the config and make sure that the helper folder exists.

    Raise `StartFailed` with the lines to show the owner, each ending in a line break.
    """
    try:
        config = load_config(config_path)
    except ConfigError as error:
        raise StartFailed(
            f"{error}\nWrite your settings to {config_path}, for example:\n{EXAMPLE_CONFIG}",
            EXIT_CONFIG_ERROR,
        ) from error

    helper_folder = config.section(BrainConfig).folder
    try:
        folder_is_new = ensure_helper_folder(helper_folder)
    except HelperError as error:
        raise StartFailed(f"{error}\n", EXIT_HELPER_ERROR) from error
    if folder_is_new:
        print(f"Created the helper folder {helper_folder}.", file=sys.stderr)
    return config


def converse(
    config: Config,
    create_brain: BrainFactory,
    listener: Listener,
    speaker: Speaker,
    *,
    on_brain_failure: Callable[[], None] | None = None,
) -> None:
    """The conversation of `chat` and of `run`, with the brain, the notices and the guard.

    `on_brain_failure` is called each time the brain raises an error.
    """
    helper_folder = config.section(BrainConfig).folder
    speaking = threading.Lock()
    with (
        contextlib.closing(create_brain(config)) as brain,
        _announcing_notices(config, brain, speaker, speaking),
    ):
        run_conversation(
            listener,
            brain if on_brain_failure is None else _FailureReportingBrain(brain, on_brain_failure),
            speaker,
            acknowledge_after=config.section(ConversationConfig).acknowledge_after_seconds,
            acknowledgement=f"One moment, {config.section(CharacterConfig).address}.",
            speaking=speaking,
            opening=SURVEY_REQUEST if needs_survey(helper_folder) else None,
            record_utterance=_utterance_recorder(helper_folder),
        )


class _FailureReportingBrain:
    """Passes each question on, and reports an error of the brain before raising it again."""

    def __init__(self, brain: Brain, report_failure: Callable[[], None]) -> None:
        self._brain = brain
        self._report_failure = report_failure

    def ask(self, text: str) -> Iterator[str]:
        try:
            yield from self._brain.ask(text)
        except Exception:
            self._report_failure()
            raise


def _utterance_recorder(helper_folder: Path) -> Callable[[str], None]:
    def record(utterance: str) -> None:
        try:
            record_utterance(helper_folder, utterance)
        except OSError:
            # The conversation goes on. Without the record, the guard finds no yes and refuses.
            logger.exception("utterance_not_recorded")

    return record


@contextlib.contextmanager
def _announcing_notices(
    config: Config, brain: Brain, speaker: Speaker, speaking: threading.Lock
) -> Iterator[None]:
    """Speak the notices of the brain, the inbox and GitHub during the `with` block."""
    folder = config.section(BrainConfig).folder
    with _watching_github(config.section(WatchConfig)) as github_sources:
        sources = [NoticeInbox(folder / INBOX_FOLDER_NAME), *github_sources]
        if isinstance(brain, NoticeSource):
            sources.append(brain)
        joined_source = SeveralSources(sources, folder / NOTICE_LOG_NAME)
        announcer = Announcer(joined_source, speaker, speaking)
        announcer.start()
        try:
            yield
        finally:
            announcer.stop()


@contextlib.contextmanager
def _watching_github(config: WatchConfig) -> Iterator[list[NoticeSource]]:
    """Watch during the `with` block. Without a repository there is nothing to watch."""
    if not config.repositories:
        yield []
        return
    watch = GitHubWatch(config.repositories, config.labels, config.every_seconds)
    watch.start()
    try:
        yield [watch]
    finally:
        watch.stop()
