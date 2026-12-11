"""What chatbots have taught the robot.

A sentence the robot doesn't know takes a chatbot to work out. Once the referee has
passed it, the robot keeps it: next time, anyone can say it, with no chatbot around.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from simon.errors import UnknownSentenceError
from simon.language import plain


class Playbook:
    def __init__(self, file: Path | None = None):
        self.file = file
        self.goals: dict[str, list] = json.loads(file.read_text()) if file and file.exists() else {}

    def __contains__(self, sentence: str) -> bool:
        return _key(sentence) in self.goals

    def goal_for(self, sentence: str) -> list:
        if sentence not in self:
            raise UnknownSentenceError(f"nobody has taught me {sentence!r}")
        return self.goals[_key(sentence)]

    def learn(self, sentence: str, goal: list) -> None:
        self.goals[_key(sentence)] = goal
        if self.file:
            self.file.write_text(json.dumps(self.goals, indent=1, ensure_ascii=False))


def _key(sentence: str) -> str:
    """The words that matter."""
    return " ".join(word for word in re.findall(r"\w+", plain(sentence)) if word not in ("and", "please"))
