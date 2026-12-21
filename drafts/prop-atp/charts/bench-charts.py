#!/usr/bin/env python3
"""Charts for the prop-atp posts: median time against size, one SVG per
family, one line per prover, from Criterion's estimates.

Usage: bench-charts.py CRITERION_DIR OUT_DIR PREFIX [PROVER ...]

CRITERION_DIR is prop's target/criterion; OUT_DIR gets PREFIX-FAMILY.svg.
With PROVER names, only those provers are drawn, in that order.
Needs gnuplot on the PATH.
"""
import json
import subprocess
import sys
from pathlib import Path

FONT = "et-book,13"  # the site's serif (css/tufte.css)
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


def chart(family: str, lines: dict, out: Path) -> None:
    """One SVG: log-scale time against size, the prover named at its last point."""
    data = out.with_suffix(".dat")
    blocks, plots, labels = [], [], []
    for index, (prover, points) in enumerate(lines.items()):
        blocks.append("\n".join(f"{n} {t}" for n, t in points))
        plots.append(
            f"'{data}' index {index} with linespoints lc rgb '#111111' "
            f"dt {DASHES[index % len(DASHES)]} pt 7 ps 0.4 notitle"
        )
        n, t = points[-1]
        labels.append(f"set label '{prover}' at {n}, {t} offset 0.8,0 font '{FONT}'")
    data.write_text("\n\n\n".join(blocks) + "\n")
    script = f"""
set terminal svg size 640,400 font '{FONT}' background rgb 'white'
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


def main() -> None:
    criterion, out_dir, prefix, *keep = sys.argv[1:]
    out_dir = Path(out_dir)
    for group in sorted(Path(criterion).iterdir()):
        if not group.is_dir() or group.name == "report":
            continue
        lines = medians(group)
        if keep:
            lines = {p: lines[p] for p in keep if p in lines}
        chart(group.name.replace("-", " "), lines, out_dir / f"{prefix}-{group.name.replace(' ', '-')}.svg")
        print(out_dir / f"{prefix}-{group.name.replace(' ', '-')}.svg")


if __name__ == "__main__":
    main()
