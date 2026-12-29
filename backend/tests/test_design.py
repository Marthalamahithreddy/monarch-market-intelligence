"""One measure for every space, corner, line and size of text. These tests read the web app's styles, so that a new page
cannot bring one of its own, and so that two parts of the app cannot change each other by sharing a name."""

import re
from collections import defaultdict

from app.config import ROOT

SRC = ROOT / "frontend" / "src"
CSS = re.sub(r"/\*.*?\*/", "", (SRC / "styles.css").read_text(), flags=re.S)
RULES = [(" ".join(sel.split()), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS)]
PAGES = {p.name: p.read_text() for p in SRC.rglob("*.tsx")}

# Marks that are drawn, not laid out: their parts stand on exact middles, or as close as a pixel.
DRAWN = (
    ".breadth", ".strip", ".normal dt .tick", ".span-track", ".tally", ".try-l", ".wheel-thumb", ".spots", ".tape",
    ".pennies", ".data-colours", ".sample > i", ".double .pair", ".segments", ".rail nav", ".rail-foot", ".chip-row",
)  # fmt: skip
# The rail's icons stay where they are when it folds. Paper has its own size.
OTHER = (".rail .item", '[data-sidebar="icons"] .rail .search input', "@page", ".year-paper .ledger")


def declared(names: str):
    for selector, body in RULES:
        for name, value in re.findall(rf"(?m)(?:^|;)\s*({names}):\s*([^;]+)", body):
            yield selector, name, " ".join(value.split())


def test_every_space_is_on_the_scale():
    own = [
        (selector, name, value)
        for selector, name, value in declared(r"(?:padding|margin)(?:-[a-z]+)*|(?:row-|column-)?gap")
        if re.search(r"\d(?:rem|px|em|mm)\b", value) and not any(part in selector for part in DRAWN + OTHER)
    ]
    # Passages of a filing are marked in the size of their own words.
    assert [o for o in own if o[0] != ":is(.passages, .told-whole) mark"] == []


def test_every_corner_and_line_is_on_the_scale():
    corners = {value for _, _, value in declared("border-radius")}
    odd = {c for c in corners if not re.search(r"var\(--r[1-4]\)", c)}
    assert odd <= {"50%", "0", "1rem", "2px", "3px", "4px", "0 4px 4px 0", "4px 0 0 4px"}  # round, or the end of a bar
    lines = {value for _, _, value in declared(r"border(?:-(?:top|bottom|left|right))?")}
    solid = {v for v in lines if re.search(r"solid var\(--(?:rule|edge)\)", v)}
    assert solid == set()


def test_controls_have_two_heights():
    heights = {
        value
        for selector, _, value in declared("min-height")
        if re.search(r"(?:button|input|select|\.chip|\.press|\.option|\.group)$", selector) and value != "0"
    }
    extra = {h for h in heights if "--control" not in h}
    assert extra <= {"2rem", "1.75rem"}  # a number inside a sentence, and a slider


def test_text_has_eight_sizes_and_three_weights():
    # The mark, the tiles of the map, and a drawing that shrinks on a phone, with its words.
    own = (".brand", ".map-cells", ".payments text", ":root[data-size=")
    sizes = {(s, v) for s, _, v in declared("font-size") if not s.startswith(own) and "@font-face" not in s}
    allowed = r"var\(--t[1-8]\)|min\(var\(--t1\), [\d.]+vw\)|inherit"
    assert {(s, v) for s, v in sizes if not re.fullmatch(allowed, v)} == set()
    weights = {(s, v) for s, _, v in declared("font-weight") if not s.startswith(own) and "@font-face" not in s}
    assert {(s, v) for s, v in weights if v not in ("400", "var(--medium)", "var(--bold)", "inherit")} == set()
    short = {v for _, _, v in declared("font")}
    assert {
        v for v in short if v != "inherit" and not re.match(r"(?:(?:400|var\(--bold\)) )?var\(--t[1-8]\) / ", v)
    } == set()
    steps = [float(re.search(rf"--t{n}: ([\d.]+)rem", CSS)[1]) for n in range(1, 9)]
    assert steps == sorted(set(steps))


def test_an_icon_means_one_thing():
    icons = re.findall(r'(?m)^  (\w+): "(M[^"]+)"', PAGES["Icons.tsx"])
    assert len(icons) > 10 and len({drawing for _, drawing in icons}) == len(icons)
    assert 'icon: "seen"' not in PAGES["Sidebar.tsx"] and '"watchlist"' not in PAGES["Portfolio.tsx"]


def test_one_name_is_one_thing():
    """Two pages once shared a name, and the headline of one turned grey because of the other."""
    laid_out = defaultdict(set)
    media = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", CSS)
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", media):
        if name := re.fullmatch(r"\.([\w-]+)", selector.strip()):
            for columns in re.findall(r"grid-template-columns:\s*([^;]+)", body):
                laid_out[name[1]].add(" ".join(columns.split()))
    assert {n: c for n, c in laid_out.items() if len(c) > 1} == {}
    themes = PAGES["AppearanceSettings.tsx"]
    assert 'className="chip"' not in themes and 'className="standing"' not in PAGES["Standing.tsx"]
