"""Plain sentences to goals, with no AI model and no internet: English, and some Chinese.

It knows a few dozen ways of asking. For anything else, let a chatbot do the
thinking: it can send `run` a goal of its own (see hand.goals).
"""

from __future__ import annotations

import re
from difflib import get_close_matches
from dataclasses import dataclass

from hand.errors import UnknownSentenceError
from hand.goals import Step
from hand.pictures import LETTER_V, SMILEY, circle, hanoi, picture, rainbow
from hand.scene import Field, Scene, in_box

# The magic word, in a few languages.
MAGIC = re.compile(
    r"[\s,，]*(?:\b(?:please|pleas|pls|plz|kindly|thanks|thank you|^(?:could|would|can|will) you|por favor|s['’]il (?:vous|te) pla[iî]t|bitte|per favore)\b|能不能|可不可以|谢谢|[请請]问?|麻[烦煩]你?|拜[托託]你?|お願いします|ください|제발)[\s,，]*",
    re.I,
)

_CHINESE = [
    ("垃圾桶|垃圾箱", "桶"), ("汉诺塔|河内塔", " hanoi "), ("笑脸", " smiley face "), ("圆圈|一圈|(?<!甜)圈", " circle "),
    ("从高到矮|从大到小", " tallest first "), ("从矮到高|从小到大|按高矮|按大小", " by height "), ("红绿灯|交通灯", " traffic light "), ("橙子|橘子|桔子", " orange "), ("李子|葡萄|紫色|紫", " plum "), ("甜甜圈|粉色", " donut "),
    ("易拉罐|汽水|可乐|饮料|罐子|罐", " soda "), ("水果", " fruits "), ("食物|吃的|零食", " food "), ("垃圾", " trash "), ("扔掉|丢掉|扔了", " throw away "), ("彩虹", " rainbow "), ("金字塔", " pyramid "), ("红色|红", " red "), ("黄色|黄", " yellow "),
    ("绿色|绿", " green "), ("蓝色|蓝", " blue "), ("所有|全部|四个|每个|东西", " all "), ("除了", " except "), ("其他|其余|剩下", " rest "),
    ("然后|接着|之后", " then "), ("和|跟|与|、", " and "), ("叠|摞|堆|塔", " stack "), ("排成|排队|一排|一行|一列", " line "),
    ("交换|对调|互换", " swap "), ("拆|推倒|分开|散开", " take apart "), ("挥手|招手|打招呼", " wave "), ("点头", " nod "),
    ("摇头", " shake your head "), ("鞠个?躬", " bow "), ("跳舞|跳个舞", " dance "), ("指", " point at "), ("别动|不许动|不要动|站住", " freeze "),
    ("收拾|打扫|清理|整理", " tidy up "), ("拿起|举起|抓起", " pick up "), ("所有积木|积木", " blocks "), ("方块|块", " block "),
]
_AT_BLOCK = r"(?:放|移|搬|摆|丢|扔|收)?(?:在|到|进)\s*(red|yellow|green|blue|orange|plum|donut|soda)\s*的?\s*(?:blocks?)?\s*的?\s*"
_CHINESE_PLACES = [
    (_AT_BLOCK + "(?:上面|上边|上|顶)", r" on \1 "), (_AT_BLOCK + "(?:左边|左面|左侧|左)", r" left of \1 "),
    (_AT_BLOCK + "(?:右边|右面|右侧|右)", r" right of \1 "), (_AT_BLOCK + "(?:前面|前边|前)", r" in front of \1 "),
    (_AT_BLOCK + "(?:后面|后边|后)", r" behind \1 "), (_AT_BLOCK + "(?:旁边|边上|旁)", r" next to \1 "),
    ("(?:放|丢|扔|收)?(?:在|到|进)?\\s*(?:盒子|箱子|桶)(?:里面|里)?", " in the bin "),
    ("(?:放|丢|扔|收)?(?:在|到|进)?\\s*(?:果篮|篮子|篮|筐)(?:里面|里)?", " in the basket "),
    ("(?:放|移|搬)?(?:在|到|回)\\s*桌(?:子|面)?上?", " on the table "),
]

_VERBS = "put|place|stack|build|make|move|wave|nod|bow|dance|point|pick|line|swap|tidy|clean|clear|throw|drop|knock|take|touch|shake|toss|sort"
_WORDS = [
    (r"on(?:to)? (?:the )?(?:table|desk|floor|ground)", "TABLE"),
    (r"(?:in|into|inside|to) (?:the )?(?:fruit )?(?:basket|bowl)", "basket"),
    # the boxes by their looks: the basket is light wood, the bin dark grey
    (r"(?:in|into|inside|to) (?:the )?(?:white|light|pale|wooden|wood|brown|beige|tan) (?:box|tray|crate|basket|bin)", "basket"),
    (r"(?:in|into|inside|to) (?:the )?(?:black|dark|grey|gray) (?:box|bin|bucket|container|can|trash can)", "bin"),
    (r"(?:in|into|inside|to) (?:the )?(?:trash |rubbish |garbage )?(?:bin|box|bucket|container|trash|rubbish|garbage)(?: can)?|away", "bin"),
    (r"fruits?", "@fruit"),
    (r"food|snacks?", "@fruit+food"),
    (r"trash|rubbish|garbage|litter|junk", "@trash"),
    (r"blocks|cubes|bricks|toys", "@blocks"),
    (r"oranges?", "orange"),
    (r"plums?|grapes?|purple (?:one|thing)", "plum"),
    (r"do(?:ugh)?nuts?", "donut"),
    (r"sodas?|colas?|coke|(?:soda |tin )?cans?(?= (?:in|into|on|onto|next|away|to|left|right|behind|up)\b)|the can", "soda"),
    (r"(?:to |on )?(?:the )?left(?: side)? of", "left_of"),
    (r"(?:to |on )?(?:the )?right(?: side)? of", "right_of"),
    (r"in front of", "in_front_of"),
    (r"behind|in back of", "behind"),
    (r"next to|beside|near|close to|alongside", "next_to"),
    (r"on top of|onto|on top|atop|over|above|upon|on", "on"),
    (r"except(?: for)?|but not|but|other than|apart from", "EXCEPT"),
    (r"(?:everything |all )?(?:else|of the rest|the rest|rest|the others?|others?|remaining)", "REST"),
    (r"everything|everyone|all|each", "ALL"),
    (r"and", "AND"),
]
_RELATIONS = ("left_of", "right_of", "in_front_of", "behind", "next_to", "on")
_NUDGES = {"left": (0, -1), "right": (0, 1), "forward": (1, 0), "closer": (1, 0), "back": (-1, 0), "backward": (-1, 0)}
_GESTURES = [
    ("wave", r"\bwav(e|ing)|\bhello\b|\bsay hi\b|\bgoodbye\b"), ("bow", r"\bbow\b|\bcurtsy"), ("dance", r"\bdanc|\bboogie|\bparty"),
    ("shake", r"\bshake\b|\bsay no\b"), ("nod", r"\bnod|\bsay yes\b"),
]
_FREEZE = r"\b(freeze|don'?t move|do not move|(stand|hold|stay|be|keep) still|do nothing|stop(?! ?light))\b"
_COUNTS = {"two": 2, "three": 3, "four": 4, "2": 2, "3": 3, "4": 4}

# What microphones hear, and what was said.
_THINGS = r"(?:(?:up|all|the|these|those|of|my|two|three|four|red|yellow|green|blue) )*"
_MISHEARD = [
    (rf"\b(?:start|stuck|stock|stalk|stark|stag|sack|snack|slack|stacked|stick|step)\b(?= {_THINGS}(?:blocks?|blogs|box|blacks?|blokes|bricks|cubes)\b)", "stack"),
    (rf"(?<=stack )({_THINGS})(?:blogs|box|blacks?|block|blokes)\b", r"\1blocks"),
    (r"\b(?:dough not|do not|don't|donor)(?= (?:on|in|into|onto|next|to|behind)\b)|(?<=the )(?:dough not|do not|don't|donor)\b", "donut"),
    (r"\bread(?= (?:block|one|cube)\b)", "red"),
    (r"(?<=the )(?:soder|solder|sofa|sodar|saudi)\b", "soda"),
    (r"\bblew(?= (?:block|one|cube)\b)", "blue"),
    (r"\b(in|into) the (?:biscuit|gasket|bracket|casket|passkey)\b", r"\1 the basket"),
    (r"\b(in|into) the (?:been|bean|ben|pin|ban|being)\b", r"\1 the bin"),
    (r"\b(?:tidy|tiny|tidi|titi|tie the|tight) (?:up|app)\b", "tidy up"),
]

# Words worth guessing at. The common little words are here so that they're left alone.
_VOCABULARY = (
    "stack build make put place move point pick line swap tidy clean throw take dance wave nod bow shake freeze "
    "blocks block red yellow green blue orange plum donut soda fruit basket bin table food trash everything rainbow pyramid "
    "smiley face circle tower traffic light left right behind front between tallest shortest apart up the on in of to and then a "
    "time what order tell write me is it joke"
).split()


@dataclass(frozen=True)
class Order:
    """What was heard."""

    said: str
    polite: bool  # was the magic word in it?
    steps: list[Step]


def said_please(sentence: str) -> bool:
    return bool(MAGIC.search(sentence))


def wants_nothing(sentence: str) -> bool:
    """Is it an order not to move?"""
    return bool(re.search(_FREEZE, plain(sentence)))


def understand(sentence: str, scene: Scene, field: Field, names: list[str]) -> Order:
    """Turn a sentence into steps. `scene` is where the blocks are now, for "swap" and the like."""
    steps = _read(plain(sentence), scene, field, names) or _read(_guess(plain(sentence)), scene, field, names)
    if not steps:
        raise UnknownSentenceError(
            f"I don't know how to do {sentence.strip()!r} on my own. Try \"Please stack the blocks\". "
            'Chatbots: send {"command": "help"}, then plan it yourself with `goal` or `moves`.'
        )
    return Order(sentence, True, steps)  # no magic word needed: people forget


def _guess(text: str) -> str:
    """The same, with every strange word swapped for the nearest one we know."""
    return re.sub(r"[a-z]{4,}", lambda word: next(iter(get_close_matches(word[0], _VOCABULARY, n=1, cutoff=0.72)), word[0]), text)


def _read(text: str, scene: Scene, field: Field, names: list[str]) -> list[Step]:
    clauses = [c.strip() for c in re.split(rf"\bthen\b|[.;!?]|\band (?=(?:{_VERBS})\b)", text)]
    return [step for c in clauses if c for step in _steps(c, text, scene, field, names)]


def plain(sentence: str) -> str:
    """Lower case, magic words gone, Chinese turned into English keywords."""
    text = MAGIC.sub(" ", sentence).lower()
    if re.search(r"[一-鿿]", text):
        for pattern, words in _CHINESE + _CHINESE_PLACES:
            text = re.sub(pattern, words, text)
    text = re.sub(r"[,，]", " and ", text).translate(str.maketrans("。；！？：’", ".;!? '"))
    for heard, said in _MISHEARD:
        text = re.sub(heard, said, text)
    text = re.sub(r"\b(after that|afterwards|next and)\b", " then ", text)
    # "find the red cube and put it in the bin" is one job, putting it there, not pointing at it first
    text = re.sub(r"\b(?:pick up|pick|grab|take|get|lift|find|locate|look for|search for|spot) (.+?) and (?:then )?(put|place|drop|throw|move|set) (?:it|them) ", r"\2 \1 ", text)
    return re.sub(r"\s+", " ", text).strip()


def _steps(clause: str, text: str, scene: Scene, field: Field, names: list[str]) -> list[Step]:
    """What a clause asks for: mostly one thing, or nothing if it means nothing to us."""
    if "hanoi" in clause:
        return hanoi([n for n in ("green", "yellow", "red") if n in names], field)
    step = _clause(clause, text, scene, field, names)
    return [] if step is None else [step]


def _clause(clause: str, text: str, scene: Scene, field: Field, names: list[str]) -> Step | None:
    """One thing to do, or None if it means nothing to us."""
    if re.search(_FREEZE, clause):
        return []
    mentioned = _grouped(_tokens(text, names), names, field)
    tokens = _grouped(_tokens(clause, names), names, field)
    picked = "ALL" not in tokens and "REST" not in tokens  # did they say which things, one by one?
    tokens = [t for token in tokens for t in ([n for n in names if n not in mentioned] if token == "REST" else [token])]
    blocks = _blocks(tokens, names)

    def has(pattern: str) -> bool:
        return bool(re.search(pattern, clause))

    emptied = re.search(r"\b(?:empty|pour|tip|dump|unload)(?: out)? (?:out )?(?:of )?(?:the |everything in the |all in the )?(basket|bin)\b", clause)
    if emptied:
        where = field.boxes[emptied[1]]
        inside = [n for n in names if n in scene and in_box(scene[n], where, field)]
        to = next((box for box in field.boxes if box != emptied[1] and box in tokens), None)
        return [["in", n, to] for n in inside] if to else [["on", n, "table"] for n in inside]
    if has(r"\bpoint|\btouch\b|\bpress\b|\bpush (?:down )?on\b|\btap\b|\bwhere|\bfind\b") and blocks:
        return [["point_at", blocks[0]]]
    if has(r"traffic.?light|stop.?light"):
        return tower([n for n in ("green", "yellow", "red") if n in names])
    if has(r"\b(swap|switch|exchange|trade)\b") and len(blocks) == 2:
        a, b = (scene[n] for n in blocks)
        return [["at", a.name, b.x, b.y, b.bottom + a.height / 2], ["at", b.name, a.x, a.y, a.bottom + b.height / 2]]
    if has(r"take .*(apart|down)|unstack|knock|spread|separate|break .*(up|down)|flatten"):
        return [["on", n, "table"] for n in blocks or names]
    if any(box in tokens for box in field.boxes):
        if not blocks and "ALL" not in tokens and "REST" not in tokens:
            return None  # it didn't catch what: something it doesn't know, for a bigger brain
        return _into_boxes(tokens, blocks or names, names, field)
    if has(r"\b(tidy|clean|clear|sort)\b") and not has(r"\bby\b"):
        return [["in", n, "basket" if field.kinds[n].group in ("fruit", "food") else "bin"] for n in blocks or names]
    relations = _relations(tokens, names)
    if relations:
        return relations
    if has(r"pyramid"):
        return pyramid([*blocks, *(n for n in names if n not in blocks)][:3], field)
    if has(r"rainbow"):
        return rainbow(blocks or names, field)
    if has(r"smil|\bface\b"):
        return picture(SMILEY, blocks or names, field)
    if has(r"circle|\bring\b"):
        return circle(blocks or names, field)
    if has(r"\bv\b|\bviam\b"):
        return picture(LETTER_V, blocks or names, field)
    if has(r"\b(height|size|(tall|short|small|big|large)(er|est)?)\b"):
        order = sorted(blocks or names, key=lambda n: field.kinds[n].height)
        return row(order[::-1] if has(r"(tall|bigg?|large?)(est)? (first|to)\b") else order, field)
    if has(r"\b(line|row|lined)\b"):
        return row(blocks or [n for n in field.group("blocks") if n in names], field)
    if "TABLE" in tokens and blocks:
        return [["on", n, "table"] for n in blocks]
    if has(r"\bbetween\b") and len(blocks) == 3:
        a, b = scene[blocks[1]], scene[blocks[2]]
        return [["at", blocks[0], (a.x + b.x) / 2, (a.y + b.y) / 2]]
    if has(r"stack|tower|pile|build|skyscraper"):
        return _tower_of(clause, blocks if picked else [n for n in blocks if n in field.group("blocks")], names)
    if len(blocks) == 1:
        return _one(clause, scene[blocks[0]] if blocks[0] in scene else None, blocks[0], field)
    return next(([[word]] for word, pattern in _GESTURES if re.search(pattern, clause)), None)


def _one(clause: str, block, name: str, field: Field) -> Step | None:
    """Things to do with a single block."""
    middle = sum(field.x) / 2, sum(field.y) / 2
    if re.search(r"pick .*up|pick up|\blift|\bgrab|\bhold|\braise", clause):
        return [["held", name]]
    if re.search(r"\b(hand|give|bring|pass) ", clause):
        return [["at", name, field.x[1], middle[1]]]
    if re.search(r"\b(middle|cent(er|re))\b", clause):
        return [["at", name, *middle]]
    for word, (dx, dy) in _NUDGES.items():
        if block is not None and re.search(rf"\b{word}s?\b", clause):
            x = min(max(block.x + 100 * dx, field.x[0]), field.x[1])
            y = min(max(block.y + 100 * dy, field.y[0]), field.y[1])
            return [["at", name, x, y]]
    return None


def _tower_of(clause: str, blocks: list[str], names: list[str]) -> Step | None:
    """A tower in the order the blocks were named, from the ground up."""
    order = list(blocks) if len(blocks) > 1 else [n for n in ("blue", "green", "yellow", "red") if n in names]
    count = next((n for word, n in _COUNTS.items() if re.search(rf"\b{word}\b", clause)), len(order))
    if len(blocks) < 2:
        order = order[-count:]
    if re.search(r"top to bottom|from the top|top down", clause):
        order.reverse()
    for name in names:
        if re.search(rf"\b{name}\b( block| one)? (on|at) (the )?top", clause):
            order = [n for n in order if n != name] + [name]
        if re.search(rf"\b{name}\b( block| one)? (on|at) (the )?bottom", clause):
            order = [name] + [n for n in order if n != name]
    return tower(order) if len(order) > 1 else None


def tower(bottom_up: list[str]) -> Step:
    return [["on", upper, lower] for lower, upper in zip(bottom_up, bottom_up[1:])]


def row(names: list[str], field: Field) -> Step:
    """Side by side, first one on the left, at most four to a row."""
    x, middle = sum(field.x) / 2, sum(field.y) / 2
    rows = [names[i : i + 4] for i in range(0, len(names), 4)]
    return [
        ["at", n, x + (r - (len(rows) - 1) / 2) * 100, middle + (i - (len(some) - 1) / 2) * 90]
        for r, some in enumerate(rows) for i, n in enumerate(some)
    ]


def pyramid(names: list[str], field: Field) -> Step:
    """Two side by side, and one on top across the gap."""
    x, y, half = sum(field.x) / 2, sum(field.y) / 2, 0.55 * field.size
    return [
        ["at", names[0], x, y - half, field.z(0)], ["at", names[1], x, y + half, field.z(0)], ["at", names[2], x, y, field.z(1)],
    ]


def _into_boxes(tokens: list[str], things: list[str], names: list[str], field: Field) -> Step:
    """`fruit in the basket and the soda in the bin`; with just one box, everything goes there."""
    boxes = [token for token in tokens if token in field.boxes]
    if len(boxes) == 1:
        return [["in", n, boxes[0]] for n in things]
    step: Step = []
    subjects: list[str] = []
    for token in tokens:
        if token in names:
            subjects.append(token)
        elif token in field.boxes:
            step, subjects = step + [["in", n, token] for n in subjects], []
    return step


def _grouped(tokens: list[str], names: list[str], field: Field) -> list[str]:
    """Spell out groups such as `fruit` or `blocks`, unless it's just `the red and blue blocks`."""
    out: list[str] = []
    for i, token in enumerate(tokens):
        if not token.startswith("@"):
            out.append(token)
            continue
        members = [n for n in field.group(*token[1:].split("+")) if n in names]
        said = tokens[: tokens.index("EXCEPT")] if "EXCEPT" in tokens[i:] else tokens
        if not any(n in members for n in said):
            out = [t for t in out if t != "ALL"] + members
    return out


def _tokens(clause: str, names: list[str]) -> list[str]:
    """The words that matter, in order: names, relations, groups and boxes."""
    patterns = [(re.compile(rf"\b(?:{p})\b"), token) for p, token in _WORDS] + [(re.compile(rf"\b{n}\b"), n) for n in names]
    tokens, at = [], 0
    while found := [(m.start(), -m.end(), token) for p, token in patterns if (m := p.search(clause, at))]:
        _, end, token = min(found)  # the earliest, and of those the longest
        tokens.append(token)
        at = -end
    return tokens


def _blocks(tokens: list[str], names: list[str]) -> list[str]:
    """The blocks a clause is about: those it names, or all of them, minus the exceptions."""
    named: list[str] = []
    banned: list[str] = []
    into = named
    for token in tokens:
        if token == "EXCEPT":
            into = banned
        elif token in names and token not in into:
            into.append(token)
    if "ALL" in tokens or (banned and not named):
        named = list(names)
    return [n for n in named if n not in banned]


def _relations(tokens: list[str], names: list[str]) -> Step:
    """Chains like `red on yellow on green`, `red and blue on green`, `red left of blue and green behind red`."""
    step: Step = []
    subjects: list[str] = []
    relation, done = None, False
    for token in tokens:
        if token in _RELATIONS:
            relation = token
        elif token == "AND" and done:
            subjects, done = [], False
        elif token == "ALL":
            subjects = list(names)
        elif token == "TABLE":
            step += [["on", n, "table"] for n in subjects]
            subjects, done = [], True
        elif token in names and relation is None:
            subjects.append(token)
        elif token in names:
            movers = [n for n in subjects if n != token]
            step += tower([token, *movers]) if relation == "on" else [[relation, n, token] for n in movers]
            subjects, relation, done = [token], None, True
    return step
