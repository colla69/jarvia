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
    assert (len(speaking_rules), len(acting_rules)) == (4, 7)
    assert all(rule.startswith("- ") for rule in speaking_rules + acting_rules)


def test_only_what_is_hard_to_undo_waits_for_a_yes():
    assert (
        "- Before anything that is hard to undo, say in one sentence exactly what you will do "
        "and wait for a yes. Silence is a no. For everything else, check that the command does "
        "what was asked, and then just do it."
    ) in character_prompt().splitlines()


@pytest.mark.parametrize("empty_text", ["", " \t\n"])
def test_an_empty_name_or_address_is_refused(empty_text):
    with pytest.raises(ValueError, match="name"):
        character_prompt(name=empty_text)
    with pytest.raises(ValueError, match="address"):
        character_prompt(address=empty_text)
