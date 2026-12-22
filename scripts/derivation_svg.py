#!/usr/bin/env python3
"""Inline SVG of a resolution derivation over p and q, for part 5.

Each clause carries a 2x2 truth table of p and q: p false in the left
column, true in the right; q false in the bottom row, true in the top.
A filled cell is a valuation the clause rules out.  site.css colours the
classes, so the figure follows the light and dark themes.

    python3 scripts/derivation_svg.py > fragment.html
"""

import re

CELL, GAP = 8, 1.5
FONT = 15


def rules_out(clause):
    """The cells (p, q) where every literal of CLAUSE is false."""
    cells = []
    for p in (0, 1):
        for q in (0, 1):
            value = {"p": p, "q": q}
            if not any(value[a] == (0 if neg else 1) for neg, a in clause):
                cells.append((p, q))
    return cells


def show(clause):
    if not clause:
        return "⊥"  # the empty clause, false
    return " ∨ ".join(("¬" if neg else "") + f'<tspan font-style="italic">{a}</tspan>'
                      for neg, a in clause)


def node(cx, baseline, clause):
    """CLAUSE as text, its grid just to its right; the pair centred on CX."""
    text = show(clause)
    width = len(re.sub(r"<[^>]+>", "", text)) * 7.2 if clause else 12
    grid = 2 * CELL + GAP
    left = cx - (width + 6 + grid) / 2
    out = [f'<text x="{left + width:.1f}" y="{baseline}" text-anchor="end">'
           f"{text}</text>"]
    x0, y0 = left + width + 6, baseline - 12.5
    ruled = rules_out(clause)
    for p in (0, 1):
        for q in (0, 1):
            x = x0 + p * (CELL + GAP)
            y = y0 + (1 - q) * (CELL + GAP)
            cls = "out" if (p, q) in ruled else "in"
            out.append(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" '
                       f'width="{CELL}" height="{CELL}"/>')
    return out


def bar(x1, x2, y, atom):
    return [f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}"/>',
            f'<text class="on" x="{x2 + 6}" y="{y + 4}">{atom}</text>']


def main():
    P, NP, Q, NQ = (False, "p"), (True, "p"), (False, "q"), (True, "q")
    leaves = [[P, Q], [NP, Q], [P, NQ], [NP, NQ]]
    xs = [70, 190, 330, 450]
    parts = []
    for x, clause in zip(xs, leaves):
        parts += node(x, 30, clause)
    parts += bar(25, 235, 46, "p") + bar(285, 495, 46, "p")
    parts += node(130, 72, [Q]) + node(390, 72, [NQ])
    parts += bar(95, 425, 88, "q")
    parts += node(260, 114, [])
    label = ("A resolution refutation drawn as a tree: p or q, not p or q, "
             "p or not q, not p or not q at the top; resolving the first two "
             "on p gives q, the last two give not q; q and not q give the "
             "empty clause, drawn as falsum. Beside each clause, a two by two truth table of "
             "p and q with the valuations it rules out filled in: one each "
             "at the top, two for q and not q, all four for the empty clause.")
    print('<figure class="derivation">')
    print(f'<svg viewBox="0 0 540 126" role="img" aria-label="{label}">')
    for part in parts:
        print("  " + part)
    print("</svg>")
    print("</figure>")


if __name__ == "__main__":
    main()
