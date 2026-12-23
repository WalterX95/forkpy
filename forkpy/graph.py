"""Calcolo delle corsie del grafo dei commit (stile gitk/Fork)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Palette delle corsie, nello spirito di Fork
LANE_COLORS = [
    "#4aa3df", "#6bbf59", "#e0a33a", "#c76bd4", "#e0603a",
    "#39bdb3", "#b6c24a", "#d4607f", "#8a7fe0", "#8fa0b0",
]


def lane_color(i: int) -> str:
    return LANE_COLORS[i % len(LANE_COLORS)]


@dataclass
class RowGraph:
    node_lane: int = 0
    width: int = 1
    through: List[int] = field(default_factory=list)              # corsie dritte
    incoming: List[int] = field(default_factory=list)             # da sopra al nodo
    outgoing: List[Tuple[int, bool]] = field(default_factory=list)  # (corsia, primo_genitore)


def compute(rows) -> List[RowGraph]:
    """rows: sequenza di oggetti con .sha (None per la riga WIP) e .parents."""
    lanes: List[Optional[str]] = []
    out: List[RowGraph] = []

    def free_lane() -> int:
        for k, v in enumerate(lanes):
            if v is None:
                return k
        lanes.append(None)
        return len(lanes) - 1

    for row in rows:
        sha = row.sha or "__WIP__"
        before = list(lanes)
        if sha in lanes:
            node = lanes.index(sha)
        else:
            node = free_lane()

        # Le corsie che attendevano questo commit vi confluiscono.
        incoming = [k for k, v in enumerate(before) if v == sha]
        for k in incoming:
            lanes[k] = None
        lanes[node] = None

        outgoing: List[Tuple[int, bool]] = []
        for n, parent in enumerate(row.parents):
            if parent in lanes:
                pl = lanes.index(parent)
            elif n == 0 and lanes[node] is None:
                pl = node
                lanes[pl] = parent
            else:
                pl = free_lane()
                lanes[pl] = parent
            outgoing.append((pl, n == 0))

        through = [k for k, v in enumerate(before)
                   if v is not None and k not in incoming]
        width = max(len(before), len(lanes), node + 1)
        out.append(RowGraph(node_lane=node, width=width, through=through,
                            incoming=incoming, outgoing=outgoing))

        while lanes and lanes[-1] is None:
            lanes.pop()

    return out


def max_width(graphs: List[RowGraph]) -> int:
    return max((g.width for g in graphs), default=1)
