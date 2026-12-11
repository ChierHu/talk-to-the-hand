import pytest

from simon.errors import UnknownSentenceError
from simon.language import simon_said, understand
from simon.scene import Block, Field

NAMES = ["red", "yellow", "green", "blue"]
FIELD = Field()
SCENE = {
    "red": Block("red", 380, -150, 8), "yellow": Block("yellow", 450, 0, 8), "green": Block("green", 380, 110, 8), "blue": Block("blue", 520, -100, 8),
}
LIGHT = [["on", "yellow", "green"], ["on", "red", "yellow"]]


@pytest.mark.parametrize("sentence, step", [
    ("Simon says build a traffic light", LIGHT),
    ("make a stop light", LIGHT),
    ("老师说 搭一个红绿灯", LIGHT),
    ("put the red block on the blue one", [["on", "red", "blue"]]),
    ("stack red on yellow on green", [["on", "red", "yellow"], ["on", "yellow", "green"]]),
    ("把红色积木放到绿色积木上面", [["on", "red", "green"]]),
    ("老师说，把黄色放在蓝色的左边", [["left_of", "yellow", "blue"]]),
    ("put red on blue and yellow on green", [["on", "red", "blue"], ["on", "yellow", "green"]]),
    ("put red on blue, yellow on green", [["on", "red", "blue"], ["on", "yellow", "green"]]),
    ("put the red and yellow blocks on green", [["on", "red", "green"], ["on", "yellow", "red"]]),
    ("stack green, yellow and red", LIGHT),
    ("from top to bottom stack red yellow green", LIGHT),
    ("build a tower of three", LIGHT),
    ("stack everything", [["on", "yellow", "red"], ["on", "green", "yellow"], ["on", "blue", "green"]]),
    ("stack everything with red on top", [["on", "green", "yellow"], ["on", "blue", "green"], ["on", "red", "blue"]]),
    ("move the red block to the left of the blue block", [["left_of", "red", "blue"]]),
    ("put green next to red", [["next_to", "green", "red"]]),
    ("put green in front of red", [["in_front_of", "green", "red"]]),
    ("put everything in the bin", [["in", n, "bin"] for n in NAMES]),
    ("tidy up", [["in", n, "bin"] for n in NAMES]),
    ("把所有积木收到盒子里", [["in", n, "bin"] for n in NAMES]),
    ("throw everything except red in the bin", [["in", n, "bin"] for n in NAMES[1:]]),
    ("put the red and blue blocks in the box", [["in", "red", "bin"], ["in", "blue", "bin"]]),
    ("put red on the table", [["on", "red", "table"]]),
    ("take it all apart", [["on", n, "table"] for n in NAMES]),
    ("swap red and blue", [["at", "red", 520, -100, 8], ["at", "blue", 380, -150, 8]]),
    ("pick up the green block", [["held", "green"]]),
    ("point at the yellow block", [["point_at", "yellow"]]),
    ("挥挥手 打招呼", [["wave"]]),
    ("wave hello", [["wave"]]),
    ("shake your head", [["shake"]]),
    ("take a bow", [["bow"]]),
    ("don't move", []),
    ("freeze", []),
    ("move red to the left", [["at", "red", 380, -240]]),
])
def test_one_step(sentence, step):
    assert understand(sentence, SCENE, FIELD, NAMES).steps == [step]


@pytest.mark.parametrize("sentence, steps", [
    ("build a traffic light, then take a bow", [LIGHT, [["bow"]]]),
    ("put red on blue and wave", [[["on", "red", "blue"]], [["wave"]]]),
    ("put red in the bin and stack the rest", [[["in", "red", "bin"]], [["on", "green", "yellow"], ["on", "blue", "green"]]]),
])
def test_several_steps(sentence, steps):
    assert understand(sentence, SCENE, FIELD, NAMES).steps == steps


def test_line_up_goes_left_to_right():
    (step,) = understand("line up blue, red and green", SCENE, FIELD, NAMES).steps
    assert [fact[1] for fact in step] == ["blue", "red", "green"]
    assert step[0][3] < step[1][3] < step[2][3]


@pytest.mark.parametrize("sentence, said", [
    ("Simon says wave", True), ("simon says, wave", True), ("Simon said wave", True), ("salmon says wave", True), ("老师说挥手", True),
    ("wave", False), ("Simon wants you to wave", False), ("Simon didn't say wave", False),
])
def test_simon(sentence, said):
    assert simon_said(sentence) is said


def test_says_so_when_it_does_not_understand():
    with pytest.raises(UnknownSentenceError, match="Chatbots"):
        understand("Simon says write me a poem", SCENE, FIELD, NAMES)
