import pytest

from hand.errors import UnknownSentenceError
from hand.language import plain, said_please, understand
from hand.scene import Thing, Field

NAMES = ["red", "yellow", "green", "blue"]
FIELD = Field()
SCENE = {
    "red": Thing("red", 380, -150, 8), "yellow": Thing("yellow", 450, 0, 8), "green": Thing("green", 380, 110, 8), "blue": Thing("blue", 520, -100, 8),
}
LIGHT = [["on", "yellow", "green"], ["on", "red", "yellow"]]


@pytest.mark.parametrize("sentence, step", [
    ("Please build a traffic light", LIGHT),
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
    ("鞠个躬", [["bow"]]),
    ("don't move", []),
    ("freeze", []),
    ("move red to the left", [["at", "red", 380, FIELD.y[0]]]),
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


@pytest.mark.parametrize("sentence, polite", [
    ("Please wave", True), ("wave, please!", True), ("Could you please wave?", True), ("pls wave", True), ("请挥手", True), ("麻烦你挥手", True),
    ("Mueve la mano, por favor", True), ("wave", False), ("Simon says wave", False), ("I'm pleased to see you wave", False),
])
def test_the_magic_word(sentence, polite):
    assert said_please(sentence) is polite


@pytest.mark.parametrize("sentence", ["Please stack everything", "stack everything, please", "Could you please stack everything?", "请, stack everything"])
def test_the_magic_word_can_go_anywhere(sentence):
    assert understand(sentence, SCENE, FIELD, NAMES).steps == understand("stack everything", SCENE, FIELD, NAMES).steps


ALL = list(FIELD.kinds)
TABLE = {n: FIELD.thing(n, 360 + 60 * (i % 4), -180 + 90 * (i // 4)) for i, n in enumerate(ALL)}
FRUIT_IN = [["in", "orange", "basket"], ["in", "plum", "basket"]]


@pytest.mark.parametrize("sentence, steps", [
    ("put the fruit in the basket", [FRUIT_IN]),
    ("put all the fruit into the fruit basket", [FRUIT_IN]),
    ("pick up the soda and place it in the basket", [[["in", "soda", "basket"]]]),
    ("grab the red block and put it on the blue one", [[["on", "red", "blue"]]]),
    ("put the fruit in the basket and the soda in the bin", [[*FRUIT_IN, ["in", "soda", "bin"]]]),
    ("put the fruit in the basket and throw the soda in the bin", [FRUIT_IN, [["in", "soda", "bin"]]]),
    ("put the fruit in the basket, throw away the trash, then stack the blocks", [
        FRUIT_IN, [["in", "soda", "bin"]], [["on", "yellow", "red"], ["on", "green", "yellow"], ["on", "blue", "green"]]]),
    ("put the donut in the basket and everything else in the bin", [[["in", "donut", "basket"], *(["in", n, "bin"] for n in ALL if n != "donut")]]),
    ("put all the blocks except red in the bin", [[["in", n, "bin"] for n in ("yellow", "green", "blue")]]),
    ("put the red and blue blocks in the bin", [[["in", "red", "bin"], ["in", "blue", "bin"]]]),
    ("tidy up", [[["in", n, "basket" if n in ("orange", "plum", "donut") else "bin"] for n in ALL]]),
    ("stack everything", [[["on", "yellow", "red"], ["on", "green", "yellow"], ["on", "blue", "green"]]]),
    ("can you put the donut on the soda", [[["on", "donut", "soda"]]]),
    ("put the can in the bin", [[["in", "soda", "bin"]]]),
    ("put the orange on the red block", [[["on", "orange", "red"]]]),
    ("put the orange to the left of the plum", [[["left_of", "orange", "plum"]]]),
    ("pick up the doughnut", [[["held", "donut"]]]),
    ("把水果放进篮子，把罐子扔进垃圾桶", [[*FRUIT_IN, ["in", "soda", "bin"]]]),
    ("把甜甜圈放到红色上面", [[["on", "donut", "red"]]]),
    ("把积木叠起来", [[["on", "yellow", "red"], ["on", "green", "yellow"], ["on", "blue", "green"]]]),
])
def test_a_table_full_of_things(sentence, steps):
    assert understand(sentence, TABLE, FIELD, ALL).steps == steps


@pytest.mark.parametrize(("heard", "said"), [
    ("Please start the blocks", "stack the blocks"),
    ("please stuck all the blogs", "stack all the blocks"),
    ("please stack the box", "stack the blocks"),
    ("put the fruit in the biscuit", "put the fruit in the basket"),
    ("put the read block in the been", "put the red block in the bin"),
    ("tidy app", "tidy up"),
])
def test_microphones_mishear(heard, said):
    assert plain(heard) == said
    assert understand(heard, TABLE, FIELD, ALL).steps == understand(said, TABLE, FIELD, ALL).steps


@pytest.mark.parametrize(("heard", "said"), [
    ("Please stak the bloks", "stack the blocks"),
    ("please make a rainboat", "make a rainbow"),
    ("please build a pyramids", "build a pyramid"),
    ("please make a smily faze", "make a smiley face"),
    ("please tidey upp", "tidy up"),
    ("please danse", "dance"),
    ("please put the dough not on the soder", "put the donut on the soda"),
])
def test_a_near_miss_is_good_enough(heard, said):
    assert understand(heard, TABLE, FIELD, ALL).steps == understand(said, TABLE, FIELD, ALL).steps


@pytest.mark.parametrize("sentence", ["Please write me a poem", "what time is it", "please tell me a joke", "please order a pizza"])
def test_nonsense_is_still_nonsense(sentence):
    with pytest.raises(UnknownSentenceError):
        understand(sentence, TABLE, FIELD, ALL)


def test_says_so_when_it_does_not_understand():
    with pytest.raises(UnknownSentenceError, match="Chatbots"):
        understand("Please write me a poem", SCENE, FIELD, NAMES)


def _in_the_basket():
    basket = FIELD.boxes["basket"]
    return {**TABLE, **{n: FIELD.thing(n, basket.x + dx, basket.y, FIELD.top + 30) for n, dx in (("orange", -30), ("plum", 30))}}


@pytest.mark.parametrize("sentence, steps", [
    ("please empty the basket", [[["on", "orange", "table"], ["on", "plum", "table"]]]),
    ("please pour the basket into the bin", [[["in", "orange", "bin"], ["in", "plum", "bin"]]]),
    ("please tip out the basket onto the table", [[["on", "orange", "table"], ["on", "plum", "table"]]]),
    ("please press the red block", [[["point_at", "red"]]]),
    ("please sort the blocks by size", [understand("please line up the blocks by size", TABLE, FIELD, ALL).steps[0]]),
])
def test_more_jobs_from_the_benchmarks(sentence, steps):
    assert understand(sentence, _in_the_basket(), FIELD, ALL).steps == steps


@pytest.mark.parametrize("sentence", ["please put the egg in the bin", "please put the cup in the basket", "please throw the sponge away"])
def test_leaves_what_it_does_not_know_to_a_bigger_brain(sentence):
    """Never 'everything in the bin' because it didn't catch what."""
    with pytest.raises(UnknownSentenceError):
        understand(sentence, TABLE, FIELD, ALL)


@pytest.mark.parametrize("sentence", ["Could you put the egg in the box", "would you stack the blocks", "Can you tidy up", "kindly stack the blocks", "麻烦把积木叠起来", "能不能把积木叠起来", "Stack the blocks, thanks"])
def test_asking_nicely_counts_as_please(sentence):
    assert said_please(sentence)


@pytest.mark.parametrize("sentence", ["Stack the blocks!", "put the egg in the box", "you can stack the blocks"])
def test_orders_are_still_orders(sentence):
    assert not said_please(sentence)


def test_no_magic_word_needed():
    """People forget to say please; the robot does it anyway."""
    assert understand("Stack the blocks", TABLE, FIELD, ALL).polite


@pytest.mark.parametrize("sentence, steps", [
    ("Could you find the red Cube and put it into the white box", [[["in", "red", "basket"]]]),
    ("find the blue block and put it in the black box", [[["in", "blue", "bin"]]]),
    ("locate the green one and drop it in the light box", [[["in", "green", "basket"]]]),
])
def test_find_it_then_put_it_somewhere_means_put_it_there(sentence, steps):
    """Not just pointing at it and calling it done: the second half is the job."""
    assert understand(sentence, SCENE, FIELD, NAMES).steps == steps
