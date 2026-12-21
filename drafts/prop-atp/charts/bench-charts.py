#!/usr/bin/env python3
"""Charts for the prop-atp posts: median time against size, one SVG per
family, one line per prover, from Criterion's estimates.

Usage: bench-charts.py [--baseline NAME] CRITERION_DIR OUT_DIR PREFIX [PROVER ...]

CRITERION_DIR is prop's target/criterion; OUT_DIR gets PREFIX-FAMILY.svg.
With PROVER names, only those provers are drawn, in that order.
--baseline reads the Criterion baseline NAME, <n>/NAME/estimates.json,
instead of "new", the latest run of each benchmark. A group with no
estimate under NAME is skipped.
Also draws PREFIX-all.svg: every family as a small multiple, on one
shared time scale.
Needs gnuplot on the PATH.

The style follows Tufte: no title in a chart (the post's heading names
it), no legend (each line is named at its end), no grid, axes spanning the
data only, ticks at the measured sizes and at round times. Lines are thin
and grey, except the few the post discusses, in black.
"""
import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

FONT = "et-book,17"  # the site's serif (css/tufte.css)
SMALL = "et-book,15"
SERIF = "et-book, Palatino, 'Palatino Linotype', 'Book Antiqua', Georgia, serif"
INK = "#111111"
GREY = "#b4b4b4"
LABEL_GREY = "#8a8a8a"

# Display names: the bench's function names, as the posts call the provers.
NAMES = {
    "tableaux": "lazy tableau",
    "tableaux via DNF": "tableau via DNF",
    "resolution": "unrestricted resolution",
    "davis-putnam": "Davis–Putnam",
    "dpll": "DPLL",
    "bdd": "BDD",
    "memoised bdd": "memoised BDD",
}
# Small-multiple titles, by Criterion group.
TITLES = {
    "excluded-middle": "excluded middle",
    "doubled": "doubled formulas",
    "random 3-cnf": "random 3-CNF",
}
# The families in the order of the posts, for the small multiples.
ORDER = ["pairs", "contradiction", "excluded-middle", "equivalences", "doubled", "pigeonhole", "random 3-cnf"]
# What the size counts, by Criterion group.
UNITS = {
    "pairs": "pairs",
    "contradiction": "pairs",
    "excluded-middle": "conjuncts",
    "equivalences": "atoms",
    "doubled": "doublings",
    "pigeonhole": "holes",
    "random 3-cnf": "atoms",
    "variable ordering": "pairs",
}
# The lines each family's text discusses, drawn in black; the others grey.
# A group not listed highlights its fastest prover at its largest size.
HIGHLIGHT = {
    "pairs": ["tableaux", "memoised bdd", "bdd"],
    "contradiction": ["tableaux", "truth table"],
    "excluded-middle": ["tableaux", "truth table"],
    "equivalences": ["truth table", "tableaux", "bdd"],
    "doubled": ["tableaux", "memoised bdd", "truth table"],
    "pigeonhole": ["memoised bdd", "dpll"],
    "random 3-cnf": ["dpll", "memoised bdd", "truth table"],
    "variable ordering": ["interleaved", "separated"],
}
# Round times for the ticks, in microseconds.
TIME_TICKS = [
    ("1 µs", 1), ("10 µs", 10), ("100 µs", 100), ("1 ms", 1e3),
    ("10 ms", 1e4), ("100 ms", 1e5), ("1 s", 1e6), ("10 s", 1e7),
]
# The smallest gap between two labels ending at the same size, as a share
# of the decades the chart spans.
GAP = 0.055


def medians(group: Path, baseline: str) -> dict[str, list[tuple[int, float]]]:
    """Median time in microseconds, by prover, by size, from `baseline`."""
    lines = {}
    for prover in sorted(p for p in group.iterdir() if p.is_dir() and p.name != "report"):
        points = []
        for size in prover.iterdir():
            estimates = size / baseline / "estimates.json"
            if size.name.isdigit() and estimates.exists():
                median = json.loads(estimates.read_text())["median"]["point_estimate"]
                points.append((int(size.name), median / 1000))
        if points:
            lines[prover.name] = sorted(points)
    return lines


def highlighted(group: str, lines: dict) -> set[str]:
    """The provers drawn in black."""
    if group in HIGHLIGHT:
        return {p for p in HIGHLIGHT[group] if p in lines}
    largest = max(pts[-1][0] for pts in lines.values())
    ends = {p: pts[-1][1] for p, pts in lines.items() if pts[-1][0] == largest}
    return {min(ends, key=ends.get)}


def spread(ends: list[tuple[str, int, float]], decades: float) -> dict[str, float]:
    """Label heights (log10 of time) for lines ending at the same size,
    pushed apart by GAP of the chart's height at least, in order."""
    gap = GAP * max(decades, 3)
    heights = {}
    by_size = {}
    for prover, n, t in ends:
        by_size.setdefault(n, []).append((math.log10(t), prover))
    for group in by_size.values():
        group.sort()
        placed = []
        for height, prover in group:
            if placed and height < placed[-1] + gap:
                height = placed[-1] + gap
            placed.append(height)
            heights[prover] = height
    return heights


def time_range(lines_list: list[dict]) -> tuple[float, float]:
    """The decades around every time of `lines_list`, as a y range."""
    times = [t for lines in lines_list for pts in lines.values() for _, t in pts]
    return 10 ** math.floor(math.log10(min(times))), 10 ** math.ceil(math.log10(max(times)))


def axes(group: str, lines: dict, y_range: tuple[float, float], font: str, times: bool = True, unit: bool = True) -> str:
    """Range-frame axes: x over the measured sizes, named by its unit when
    `unit`; y over round times, named only when `times`."""
    sizes = sorted({n for pts in lines.values() for n, _ in pts})
    low, high = y_range
    ticks = ", ".join(
        f"'{name if times else ''}' {value}" for name, value in TIME_TICKS if low <= value <= high
    )
    span = sizes[-1] - sizes[0] or 1
    return f"""
set logscale y
set yrange [{low}:{high}]
set ytics ({ticks}) font '{font}'
set xrange [{sizes[0] - 0.02 * span}:{sizes[-1] + 0.02 * span}]
set xtics ({", ".join(str(n) for n in sizes)}) font '{font}'
{f"set xlabel '{UNITS.get(group, 'n')}' font '{font}'" if unit else "unset xlabel"}
unset ylabel
set border 3 lc rgb '{INK}'
set tics nomirror out scale 0.5
"""


def series(group: str, lines: dict, data: Path, labelled: bool, y_range, font: str) -> tuple[str, str]:
    """The plot clauses and the end labels of one family's lines, grey
    first so that the black ones are drawn on top."""
    black = highlighted(group, lines)
    order = sorted(lines, key=lambda p: p in black)
    decades = math.log10(y_range[1] / y_range[0])
    heights = spread([(p, lines[p][-1][0], lines[p][-1][1]) for p in order if labelled or p in black], decades)
    plots, labels = [], []
    for index, prover in enumerate(order):
        colour, width = (INK, 2) if prover in black else (GREY, 1)
        plots.append(
            f"'{data}' index {index} with linespoints lc rgb '{colour}' lw {width} "
            f"pt 7 ps 0.35 notitle"
        )
        if prover in heights:
            n = lines[prover][-1][0]
            text_colour = INK if prover in black else LABEL_GREY
            labels.append(
                f"set label '{NAMES.get(prover, prover)}' at {n}, {10 ** heights[prover]} "
                f"offset 0.6,0 font '{font}' tc rgb '{text_colour}'"
            )
    data.write_text("\n\n\n".join("\n".join(f"{n} {t}" for n, t in lines[p]) for p in order) + "\n")
    return ", ".join(plots), "\n".join(labels)


def serif(out: Path) -> None:
    """An SVG loaded as <img> cannot use the page's web fonts: fall back to
    a serif the reader has."""
    svg = out.read_text()
    out.write_text(svg.replace('font-family="et-book"', f'font-family="{SERIF}"'))


def chart(group: str, lines: dict, out: Path) -> None:
    """One family: log-scale time against size, every line named at its end."""
    data = out.with_suffix(".dat")
    y_range = time_range([lines])
    plots, labels = series(group, lines, data, True, y_range, FONT)
    script = f"""
set terminal svg size 960,560 dynamic font '{FONT}' background rgb 'white'
set output '{out}'
{axes(group, lines, y_range, FONT)}
set rmargin 17
{labels}
plot {plots}
"""
    subprocess.run(["gnuplot"], input=script, text=True, check=True)
    data.unlink()
    serif(out)


def multiples(families: list[tuple[str, dict]], out: Path) -> None:
    """Every family, small, on one shared time scale: only the black lines
    are named."""
    y_range = time_range([lines for _, lines in families])
    # Two columns, drawn at about the width of the text, so the type is
    # read at its own size, not scaled down.
    columns = 2
    rows = math.ceil(len(families) / columns)
    parts, data_files = [], []
    for index, (group, lines) in enumerate(families):
        data = out.with_name(f"{out.stem}-{index}.dat")
        data_files.append(data)
        plots, labels = series(group, lines, data, False, y_range, SMALL)
        first_column = index % columns == 0
        parts.append(f"""
unset label
{axes(group, lines, y_range, SMALL, first_column, False)}
set title '{TITLES.get(group, group)}, by {UNITS.get(group, "size")}' font '{SMALL}'
{labels}
plot {plots}
""")
    script = f"""
set terminal svg size 860,{340 * rows} dynamic font '{SMALL}' background rgb 'white'
set output '{out}'
set multiplot layout {rows},{columns} margins 0.1,0.86,0.03,0.97 spacing 0.2,0.09
{"".join(parts)}
unset multiplot
"""
    subprocess.run(["gnuplot"], input=script, text=True, check=True)
    for data in data_files:
        data.unlink()
    serif(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Charts from Criterion's estimates.")
    parser.add_argument("--baseline", default="new", help='Criterion baseline to read (default "new", the latest run)')
    parser.add_argument("criterion", help="prop's target/criterion")
    parser.add_argument("out_dir", help="where the SVGs go")
    parser.add_argument("prefix", help="file name prefix: PREFIX-FAMILY.svg")
    parser.add_argument("keep", nargs="*", metavar="PROVER", help="only these provers, in this order")
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    prefix = args.prefix
    families = {}
    for group in sorted(Path(args.criterion).iterdir()):
        if not group.is_dir() or group.name == "report":
            continue
        lines = medians(group, args.baseline)
        if args.keep:
            lines = {p: lines[p] for p in args.keep if p in lines}
        if not lines:
            print(f"skipped {group.name}: no estimates under {args.baseline}", file=sys.stderr)
            continue
        out = out_dir / f"{prefix}-{group.name.replace(' ', '-')}.svg"
        chart(group.name, lines, out)
        print(out)
        if group.name in UNITS and group.name != "variable ordering":
            families[group.name] = lines
    if families:
        out = out_dir / f"{prefix}-all.svg"
        multiples([(g, families[g]) for g in ORDER if g in families], out)
        print(out)


if __name__ == "__main__":
    main()
