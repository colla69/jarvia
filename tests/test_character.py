import pytest

from jarvia.character import character_prompt


def test_the_prompt_holds_the_name_and_the_address():
    prompt = character_prompt("Ada", "captain")

    assert prompt.startswith("You are Ada, the voice assistant of the person you are talking to.")
    assert 'Address them as "captain".' in prompt
    assert "After that it is the decision of captain." in prompt


def test_the_defaults_are_jarvia_and_sir():
    assert character_prompt() == character_prompt("Jarvia", "sir")


def test_each_rule_is_one_line():
    introduction, speaking, acting = character_prompt().split("\n\n")

    assert "\n" not in introduction
    assert speaking.splitlines()[0] == "How you speak:"
    assert acting.splitlines()[0] == "How you act:"
    speaking_rules = speaking.splitlines()[1:]
    acting_rules = acting.splitlines()[1:]
    assert (len(speaking_rules), len(acting_rules)) == (6, 7)
    assert all(rule.startswith("- ") for rule in speaking_rules + acting_rules)


def test_the_character_does_not_wait_for_a_yes():
    prompt = character_prompt("Ada", "captain")

    assert (
        "- Do what is asked without asking for permission. Check that the command does what was "
        "asked and nothing more, and then run it. Ask one short question only when the words of "
        "captain leave open what to delete, send or overwrite."
    ) in prompt.splitlines()
    assert "wait for a yes" not in prompt
    assert "Silence is a no" not in prompt


@pytest.mark.parametrize("empty_text", ["", " \t\n"])
def test_an_empty_name_or_address_is_refused(empty_text):
    with pytest.raises(ValueError, match="name"):
        character_prompt(name=empty_text)
    with pytest.raises(ValueError, match="address"):
        character_prompt(address=empty_text)


def test_the_prompt_asks_for_links():
    prompt = character_prompt()

    assert "No markdown, no lists and no code, except for links." in prompt
    assert "no links" not in prompt
    assert "write the name as a Markdown link" in prompt
    assert "Never say an address, and never guess one." in prompt


def test_the_prompt_asks_for_numbers_in_digits():
    prompt = character_prompt()

    assert "Write every number in digits, such as issue 229," in prompt
    assert "write no # before a number." in prompt
    assert "[issue 42](https://example.org/42)" in prompt
    assert "forty-two" not in prompt
    assert "the way a person says them" not in prompt
