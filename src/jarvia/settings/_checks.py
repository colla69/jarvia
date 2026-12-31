"""The checks that several sections of the config file share."""


class ConfigError(Exception):
    """The config file cannot be used. The message names the file and the problem."""


def reject_unknown_keys(table: dict, known_keys: set[str], prefix: str) -> None:
    for key in table:
        if key not in known_keys:
            raise ConfigError(f"unknown key {prefix}{key}")


def non_empty_text(setting: object, key: str) -> str:
    if not isinstance(setting, str):
        raise ConfigError(f"{key} must be a text in quotes")
    if not setting.strip():
        raise ConfigError(f"{key} must not be empty")
    return setting


def non_empty_texts(setting: object, key: str) -> tuple[str, ...]:
    if (
        not isinstance(setting, list)
        or not setting
        or not all(isinstance(text, str) and text.strip() for text in setting)
    ):
        raise ConfigError(
            f"{key} must be a list of one or more texts in quotes, none of them empty"
        )
    return tuple(setting)


def true_or_false(setting: object, key: str) -> bool:
    if not isinstance(setting, bool):
        raise ConfigError(f"{key} must be true or false")
    return setting


def number_of_zero_or_more(setting: object, key: str) -> float:
    return number_of_at_least(0, setting, key)


def number_of_at_least(minimum: float, setting: object, key: str) -> float:
    # In Python, true and false count as numbers too. "Not >=" also refuses TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not setting >= minimum:
        raise ConfigError(f"{key} must be a number of {minimum} or more")
    return setting
