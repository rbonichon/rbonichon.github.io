#!/usr/bin/env python3
"""Charts for the prop-atp posts: median time against size, one SVG per
family, one line per prover, from Criterion's estimates.

Usage: bench-charts.py CRITERION_DIR OUT_DIR PREFIX [PROVER ...]

CRITERION_DIR is prop's target/criterion; OUT_DIR gets PREFIX-FAMILY.svg.
With PROVER names, only those provers are drawn, in that order.
Needs gnuplot on the PATH.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

FONT = "et-book,17"  # the site's serif (css/tufte.css)
SERIF = "et-book, Palatino, 'Palatino Linotype', 'Book Antiqua', Georgia, serif"
DASHES = ["1", "2", "3", "4", "5", "(10,4,2,4)", "(2,6)", "(12,6)"]


def medians(group: Path) -> dict[str, list[tuple[int, float]]]:
    """Median time in microseconds, by prover, by size."""
    lines = {}
    for prover in sorted(p for p in group.iterdir() if p.is_dir() and p.name != "report"):
        points = []
        for size in prover.iterdir():
            estimates = size / "new" / "estimates.json"
            if size.name.isdigit() and estimates.exists():
                median = json.loads(estimates.read_text())["median"]["point_estimate"]
                points.append((int(size.name), median / 1000))
        if points:
            lines[prover.name] = sorted(points)
    return lines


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
# Chart titles, by Criterion group.
TITLES = {
    "excluded-middle": "excluded middle",
    "doubled": "doubled formulas",
    "random 3-cnf": "random 3-CNF",
}
# The smallest gap between two labels ending at the same size, as a share
# of the decades the chart spans.
GAP = 0.055


def spread(ends: list[tuple[str, int, float]]) -> dict[str, float]:
    """Label heights (log10 of time) for lines ending at the same size,
    pushed apart by GAP of the chart's height at least, in order."""
    logs = [math.log10(t) for _, _, t in ends]
    gap = GAP * max(max(logs) - min(logs), 3)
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


def chart(family: str, lines: dict, out: Path) -> None:
    """One SVG: log-scale time against size, the prover named at its last point."""
    data = out.with_suffix(".dat")
    blocks, plots, labels = [], [], []
    heights = spread([(p, pts[-1][0], pts[-1][1]) for p, pts in lines.items()])
    for index, (prover, points) in enumerate(lines.items()):
        blocks.append("\n".join(f"{n} {t}" for n, t in points))
        plots.append(
            f"'{data}' index {index} with linespoints lc rgb '#111111' lw 1.5 "
            f"dt {DASHES[index % len(DASHES)]} pt 7 ps 0.4 notitle"
        )
        n = points[-1][0]
        name = NAMES.get(prover, prover)
        labels.append(
            f"set label '{name}' at {n}, {10 ** heights[prover]} offset 0.8,0 font '{FONT}'"
        )
    data.write_text("\n\n\n".join(blocks) + "\n")
    script = f"""
set terminal svg size 960,560 dynamic font '{FONT}' background rgb 'white'
set output '{out}'
set logscale y
set format y '10^{{%L}}'
set ylabel 'median time (µs)'
set xlabel 'n'
set title '{family}'
set border 3
set tics nomirror out
set rmargin 16
{chr(10).join(labels)}
plot {', '.join(plots)}
"""
    subprocess.run(["gnuplot"], input=script, text=True, check=True)
    data.unlink()
    # An SVG loaded as <img> cannot use the page's web fonts: fall back to
    # a serif the reader has.
    svg = out.read_text()
    out.write_text(svg.replace("font-family=\"et-book\"", f"font-family=\"{SERIF}\""))


def main() -> None:
    criterion, out_dir, prefix, *keep = sys.argv[1:]
    out_dir = Path(out_dir)
    for group in sorted(Path(criterion).iterdir()):
        if not group.is_dir() or group.name == "report":
            continue
        lines = medians(group)
        if keep:
            lines = {p: lines[p] for p in keep if p in lines}
        chart(TITLES.get(group.name, group.name), lines, out_dir / f"{prefix}-{group.name.replace(' ', '-')}.svg")
        print(out_dir / f"{prefix}-{group.name.replace(' ', '-')}.svg")


if __name__ == "__main__":
    main()
