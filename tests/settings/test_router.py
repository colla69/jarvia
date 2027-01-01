import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.router import RouterConfig


@pytest.mark.parametrize("router_section", ["", "[router]\n"])
def test_the_router_settings_have_defaults(config_path, router_section):
    config_path.write_text(router_section)

    router = load_config(config_path).section(RouterConfig)

    assert router == RouterConfig(enabled=True, model="haiku", timeout_seconds=3.0)


@pytest.mark.parametrize("timeout_seconds", [0.5, 30])
def test_the_timeout_may_reach_its_limits(config_path, timeout_seconds):
    config_path.write_text(
        f'[router]\nenabled = false\nmodel = "sonnet"\ntimeout_seconds = {timeout_seconds}\n'
    )

    router = load_config(config_path).section(RouterConfig)

    assert router == RouterConfig(enabled=False, model="sonnet", timeout_seconds=timeout_seconds)


@pytest.mark.parametrize(
    ("router_line", "problem"),
    [
        ("timeout_seconds = 0.4", "router.timeout_seconds must be a number from 0.5 to 30"),
        ("timeout_seconds = 31", "router.timeout_seconds must be a number from 0.5 to 30"),
        ('timeout_seconds = "3"', "router.timeout_seconds must be a number from 0.5 to 30"),
        ("timeout_seconds = true", "router.timeout_seconds must be a number from 0.5 to 30"),
        ("timeout_seconds = nan", "router.timeout_seconds must be a number from 0.5 to 30"),
        ('enabled = "yes"', "router.enabled must be true or false"),
        ('model = ""', "router.model must not be empty"),
        ("timeout = 3", "unknown key router.timeout"),
    ],
)
def test_a_wrong_router_setting_is_refused(config_path, router_line, problem):
    config_path.write_text(f"[router]\n{router_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)
