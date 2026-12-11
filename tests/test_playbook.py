"""What a chatbot works out once, the robot can do by itself from then on."""

import pytest

from simon.errors import UnknownSentenceError
from simon.playbook import Playbook

TOWERS = [["on", "red", "blue"], ["on", "yellow", "green"]]


def test_remembers_a_goal_however_the_sentence_is_dressed_up():
    book = Playbook()
    book.learn("Simon says build two towers", TOWERS)
    assert book.goal_for("simon says: Build two towers, please!") == TOWERS


def test_a_sentence_it_was_never_taught():
    with pytest.raises(UnknownSentenceError, match="write me a poem"):
        Playbook().goal_for("Simon says write me a poem")


def test_survives_a_restart(tmp_path):
    Playbook(tmp_path / "learned.json").learn("Simon says build two towers", TOWERS)
    assert Playbook(tmp_path / "learned.json").goal_for("Simon says build two towers") == TOWERS
