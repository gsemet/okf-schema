"""Tests of the metro map of a use case: layout, plain lines, cycles, SVG and walk count."""

from __future__ import annotations

import re
from pathlib import Path

from parametrization import Parametrization

from okf_schema.okfreq.html_metro import (
    _dots,
    build_metro_map,
    half_up,
    map_summary,
    metro_list,
    metro_svg,
    path_class,
    walk_count,
)
from okf_schema.okfreq.html_model import (
    MainPath,
    Model,
    PathStep,
    Scenario,
    Transition,
    build_model,
)
from tests.test_okfreq_acceptance_paths import SWRS_1, SWRS_2
from tests.test_okfreq_html_report import REPO_ROOT, rich_project


def make_path(identifier: str, *steps: str) -> MainPath:
    """Build a path from ``"state"``, ``"state>ID"`` (behaviour) and ``"state|ID"`` (option)."""
    path = MainPath(identifier, f"Path {identifier}")
    for spec in steps:
        state, _, rest = spec.partition(">")
        state, _, option = state.partition("|")
        step = PathStep(state)
        if rest:
            step.via = Transition(rest, f"label of {rest}")
        if option:
            step.options.append(Transition(option, f"other outcome {option}", "refusal"))
        path.steps.append(step)
    return path


LINEAR = [make_path("S1", "a>" + SWRS_1, "b", "c")]
SHARED = [
    make_path("S1", "a", "b", "c"),
    make_path("S2", "a", "x", "c"),
    make_path("S3", "y", "x", "c"),
]
LOOP = [make_path("S1", "a", "b", "c"), make_path("S2", "b", "a")]
SELF = [make_path("S1", "a", "a", "b")]
PAIR = [make_path("S1", "a>" + SWRS_1, "b"), make_path("S2", "a>" + SWRS_2, "b")]
MIXED = [make_path("S1", "a>" + SWRS_1, "b", "c|" + SWRS_2, "d"), make_path("S2", "e", "b", "f")]
ALONE = [
    make_path("S1", "a", "b", "c", "d"),
    make_path("S2", "a", "x", "d"),
    make_path("S3", "p", "q"),
    make_path("S4", "r", "s"),
]
FOUR = [make_path(f"S{i}", f"s{i}", "end") for i in range(1, 5)]
UNKNOWN = [make_path("S1", "a>SwRS-nobody-1", "b|SwRS-nobody-2")]
CASES = {
    "linear": LINEAR,
    "shared": SHARED,
    "loop": LOOP,
    "self": SELF,
    "pair": PAIR,
    "mixed": MIXED,
    "alone": ALONE,
    "four": FOUR,
    "unknown": UNKNOWN,
}


def check_invariants(paths: list[MainPath]) -> None:
    """No two states share a place, and every consecutive pair of every path has its line."""
    mp = build_metro_map(paths)
    places = [(n.col, n.row) for n in mp.nodes]
    assert len(places) == len(set(places)), places
    lines = {(e.a.key, e.b.key, e.via.id if e.via else "") for e in mp.edges}
    for path in paths:
        for before, after in zip(path.steps, path.steps[1:], strict=False):
            assert (before.state, after.state, before.via.id if before.via else "") in lines
    assert mp.rows == len({n.row for n in mp.nodes})


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="linear", key="linear")
@Parametrization.case(name="shared", key="shared")
@Parametrization.case(name="loop", key="loop")
@Parametrization.case(name="self", key="self")
@Parametrization.case(name="pair", key="pair")
@Parametrization.case(name="mixed", key="mixed")
@Parametrization.case(name="alone", key="alone")
@Parametrization.case(name="four", key="four")
@Parametrization.case(name="unknown", key="unknown")
def test_every_step_has_its_line_and_no_two_states_overlap(tmp_path: Path, key: str) -> None:
    paths = CASES[key]
    check_invariants(paths)
    model = build_model(rich_project(tmp_path))
    svg = metro_svg(model, paths, "default/StRS-default-001")
    centres = re.findall(
        r'<g class="st[^"]*" data-state="[^"]*"><title>[^<]*</title>'
        r'<circle cx="([\d.]+)" cy="([\d.]+)"',
        svg,
    )
    assert len(centres) == len(build_metro_map(paths).nodes) and len(centres) == len(set(centres))
    edges = build_metro_map(paths).edges
    assert len(re.findall(r'<(?:a|g) class="tr[ "]', svg)) - svg.count('class="tr opt"') == len(
        edges
    )
    assert svg.count('class="hit"') == len(edges)
    assert svg.startswith('<svg class="metro"') and svg.endswith("</svg>")
    assert metro_list(model, paths, "default/StRS-default-001").startswith(
        '<div class="metro-list">'
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_plain_lines_have_no_pill_and_no_link_and_cited_ones_have_both(tmp_path: Path) -> None:
    model = build_model(rich_project(tmp_path))
    plain = metro_svg(model, [make_path("S1", "a", "b")], "default/x")
    assert 'class="tr plain"' in plain and "<a " not in plain and 'class="pill' not in plain
    assert "data-step-0" in plain and 'class="hit"' in plain
    cited = metro_svg(model, LINEAR, "default/x")
    assert f'<a class="tr" href="../{SWRS_1}/index.html"' in cited and 'class="pill ' in cited
    unknown = metro_svg(model, UNKNOWN, "default/x")
    assert "<a " not in unknown and "SwRS-nobody-1" in unknown


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_a_way_back_is_an_arc_under_the_line_and_a_self_step_a_loop() -> None:
    mp = build_metro_map(LOOP)
    back = [e for e in mp.edges if e.back]
    assert [(e.a.key, e.b.key) for e in back] == [("b", "a")]
    assert [n.col for n in mp.nodes if n.key in ("a", "b", "c")] == [0, 1, 2]
    loop = build_metro_map(SELF)
    assert [e.back for e in loop.edges] == [True, False]
    pair = build_metro_map(PAIR)
    assert [e.arc for e in pair.edges] == [False, True]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_back_edges_do_not_stop_the_columns_from_settling(tmp_path: Path) -> None:
    ring = [make_path("S1", "a", "b", "c", "a"), make_path("S2", "c", "b")]
    check_invariants(ring)
    model = build_model(rich_project(tmp_path))
    assert metro_svg(model, ring, "default/x").count("<circle") >= 3
    plain_back = metro_svg(model, [make_path("S1", "a", "b", "a")], "default/x")
    assert 'class="tr plain back"' in plain_back


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_the_fourth_path_reuses_the_third_colour() -> None:
    assert [path_class(i) for i in range(5)] == [
        "path-1",
        "path-2",
        "path-3",
        "path-3",
        "path-3",
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_a_state_shared_by_two_paths_is_drawn_once(tmp_path: Path) -> None:
    mp = build_metro_map(SHARED)
    assert sorted(n.key for n in mp.nodes) == ["a", "b", "c", "x", "y"]
    shared = next(n for n in mp.nodes if n.key == "a")
    assert shared.paths == {0, 1}
    model = build_model(rich_project(tmp_path))
    svg = metro_svg(model, SHARED, "default/x")
    assert svg.count('data-state="a"') == 1 and "(paths 1, 2)" in svg


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_this_repository_main_paths_are_laid_out_without_overlap() -> None:
    model: Model = build_model(REPO_ROOT / "requirements")
    paths = model.paths["StRS-OKFSCHEMA-OKFREQ-001"]
    assert [p.id for p in paths] == ["S1", "S2", "S3"]
    check_invariants(paths)
    svg = metro_svg(model, paths, "okfreq/StRS-OKFSCHEMA-OKFREQ-001")
    assert svg.count('class="tr plain"') == 4 and "<a " not in svg
    for source in model.paths.values():
        check_invariants(source)
        metro_svg(model, source, "x/y")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_walk_count_counts_scenarios_and_plain_lines(tmp_path: Path) -> None:
    model = build_model(rich_project(tmp_path))
    assert walk_count(model, []) == 0
    assert walk_count(model, [MainPath("S1", "t")]) == 0
    assert walk_count(model, [make_path("S1", "a", "b", "c")]) == 2
    cited = walk_count(model, [make_path("S1", "a>" + SWRS_1, "b")])
    assert cited == 2  # SwRS-default-001 declares S1 and S2 as scenarios
    with_option = walk_count(model, [make_path("S1", "a|" + SWRS_2, "b")])
    assert with_option >= 1
    assert walk_count(model, [make_path("S1", "a", "a")], limit=3) == 3


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_map_summary_drops_the_sentence_on_behaviours_when_none_is_cited(tmp_path: Path) -> None:
    model = build_model(rich_project(tmp_path))
    plain = map_summary(model, [make_path("S1", "a", "b")])
    assert "different ways" in plain and "tested one by one" not in plain
    cited = map_summary(model, LINEAR)
    assert "<b>1</b> behaviours" in cited and "tested one by one" in cited


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S14
@Parametrization.autodetect_parameters()
@Parametrization.case(name="tie-200", value=200.5, expected=201)
@Parametrization.case(name="tie-211", value=211.5, expected=212)
@Parametrization.case(name="tie-222", value=222.5, expected=223)
@Parametrization.case(name="tie-233", value=233.5, expected=234)
@Parametrization.case(name="whole", value=91.0, expected=91)
@Parametrization.case(name="half", value=0.5, expected=1)
@Parametrization.case(name="ordinary", value=12.4, expected=12)
def test_the_rounding_helper_takes_the_larger_value_at_a_tie(value: float, expected: int) -> None:
    assert half_up(value) == expected
    assert isinstance(half_up(value), int)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S14
def test_scenario_dots_on_a_tie_are_written_with_the_larger_value() -> None:
    dots = [Scenario("S1", "nominal", "a"), Scenario("S2", "nominal", "b")]
    assert re.findall(r'cx="([^"]+)"', _dots(dots, 206, 100, True)) == ["201", "212"]
    assert re.findall(r'cx="([^"]+)"', _dots(dots, 206.5, 100.5, False)) == ["207", "218"]
    assert re.findall(r'cy="([^"]+)"', _dots(dots, 206, 100.5, True)) == ["101", "101"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S14
def test_the_width_of_a_map_on_a_tie_is_rounded_up(tmp_path: Path) -> None:
    model = build_model(rich_project(tmp_path))
    svg = metro_svg(model, MIXED, "default/x")
    width = re.search(r'<svg class="metro" width="(\d+)"', svg)
    assert width is not None
    full = int(width[1])
    assert full * 0.85 == 756.5
    assert "--okfreq-map-width:757px" in svg


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S14
@Parametrization.autodetect_parameters()
@Parametrization.case(name="linear", paths=LINEAR)
@Parametrization.case(name="shared", paths=SHARED)
@Parametrization.case(name="loop", paths=LOOP)
@Parametrization.case(name="self", paths=SELF)
@Parametrization.case(name="pair", paths=PAIR)
@Parametrization.case(name="mixed", paths=MIXED)
@Parametrization.case(name="alone", paths=ALONE)
def test_no_number_of_a_map_ends_in_a_decimal_point_and_a_zero(
    tmp_path: Path, paths: list[MainPath]
) -> None:
    svg = metro_svg(build_model(rich_project(tmp_path)), paths, "default/x")
    assert not re.search(r"\d\.0(?!\d)", svg), re.findall(r".{12}\d\.0(?!\d).{6}", svg)[:3]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_the_pill_of_an_option_carries_no_dash_attribute_and_the_option_line_keeps_its(
    tmp_path: Path,
) -> None:
    model = build_model(rich_project(tmp_path))
    svg = metro_svg(model, MIXED, "default/x")
    option = re.search(r'<[ag] class="tr opt".*?</[ag]>', svg, re.DOTALL)
    assert option is not None
    pills = re.findall(r"<rect [^>]*>", option[0])
    assert pills and all("stroke-dasharray" not in rect for rect in pills)
    assert all('class="pill' in rect for rect in pills)
    assert 'class="ln alt"' in option[0] and 'stroke-dasharray="3 3"' in option[0]
    # a pill of a step that is not an option has none either
    assert "stroke-dasharray" not in "".join(re.findall(r"<rect [^>]*>", svg))
