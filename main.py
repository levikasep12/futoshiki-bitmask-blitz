#!/usr/bin/env python3
"""Futoshiki Blitz solver: bitmask domains, propagation, MRV search.

Each cell carries a domain as a bitmask (bit v-1 set means value v
is still possible). Three deductions run to a fixed point before any
guess: a settled cell removes its value from every row/column peer;
an inequality a < b trims a to values below b's maximum and b to
values above a's minimum; and a value that fits in only one cell of
a row or column is placed there (hidden single). Search then picks
the open cell with the fewest candidates (ties broken by degree)
and tries its values in order, propagating after each guess.

Inequality chains also give static bounds: the longest chain ending
at a cell is its minimum possible value, the longest chain starting
there bounds its maximum, and domains start trimmed to that window.

Reads the single batch file in /input and writes the solved grids
to the matching file in /output, puzzles in input order. With two
command-line arguments it reads and writes those paths instead, for
local timing. Standard library only, deterministic.
"""

import os
import sys
from pathlib import Path

POPCOUNT = [bin(i).count("1") for i in range(256)]
LOWBIT = [0] * 256
for _i in range(1, 256):
    LOWBIT[_i] = (_i & -_i).bit_length()  # value of the lowest set bit


def solve(n, givens, inequalities):
    cells = n * n
    full = (1 << n) - 1
    peers = []
    for idx in range(cells):
        r, c = divmod(idx, n)
        group = {r * n + k for k in range(n)} | {k * n + c for k in range(n)}
        group.discard(idx)
        peers.append(sorted(group))
    units = ([[r * n + k for k in range(n)] for r in range(n)]
             + [[k * n + c for k in range(n)] for c in range(n)])
    less_than = [[] for _ in range(cells)]    # cells this one must be below
    greater_than = [[] for _ in range(cells)]  # cells this one must exceed
    for a, b in inequalities:
        less_than[a].append(b)
        greater_than[b].append(a)

    # Static bounds from inequality chain lengths (the graph is a DAG
    # of adjacent cells; memoised longest paths both ways).
    def longest(start, edges, memo):
        if start in memo:
            return memo[start]
        memo[start] = 0
        best = 0
        for nxt in edges[start]:
            best = max(best, 1 + longest(nxt, edges, memo))
        memo[start] = best
        return best

    memo_down, memo_up = {}, {}
    domains = []
    for idx in range(cells):
        lo = longest(idx, greater_than, memo_down) + 1
        hi = n - longest(idx, less_than, memo_up)
        mask = 0
        for v in range(lo, hi + 1):
            mask |= 1 << (v - 1)
        domains.append(mask & full)
    for idx, value in enumerate(givens):
        if value:
            domains[idx] = 1 << (value - 1)

    below = [0] * (n + 2)   # below[v]: mask of values < v
    above = [0] * (n + 2)   # above[v]: mask of values > v
    for v in range(1, n + 2):
        below[v] = (1 << (v - 1)) - 1
        above[v] = full & ~((1 << v) - 1)

    def propagate(dom):
        """Run deductions to a fixed point; False on contradiction."""
        changed = True
        while changed:
            changed = False
            for idx in range(cells):
                mask = dom[idx]
                if mask == 0:
                    return False
                if mask & (mask - 1) == 0:  # settled: clear peers
                    for peer in peers[idx]:
                        if dom[peer] & mask:
                            if dom[peer] == mask:
                                return False
                            dom[peer] &= ~mask
                            if dom[peer] == 0:
                                return False
                            changed = True
            for a, b in inequalities:
                da, db = dom[a], dom[b]
                na = da & below[db.bit_length()]       # a < max(b)
                nb = db & above[LOWBIT[da]]            # b > min(a)
                if na != da:
                    if na == 0:
                        return False
                    dom[a] = na
                    changed = True
                if nb != db:
                    if nb == 0:
                        return False
                    dom[b] = nb
                    changed = True
            for unit in units:  # hidden singles
                for v in range(1, n + 1):
                    bit = 1 << (v - 1)
                    spot = -1
                    count = 0
                    for idx in unit:
                        if dom[idx] & bit:
                            count += 1
                            spot = idx
                            if count > 1:
                                break
                    if count == 0:
                        return False
                    if count == 1 and dom[spot] != bit:
                        dom[spot] = bit
                        changed = True
        return True

    def search(dom):
        if not propagate(dom):
            return None
        pick, pick_size, pick_degree = -1, n + 1, -1
        for idx in range(cells):
            size = POPCOUNT[dom[idx]]
            if size > 1:
                degree = len(less_than[idx]) + len(greater_than[idx])
                if size < pick_size or (size == pick_size and degree > pick_degree):
                    pick, pick_size, pick_degree = idx, size, degree
        if pick < 0:
            return dom
        # Least-constraining value first: the guess that rules out
        # the fewest peer candidates tends to be the surviving one.
        candidates = []
        mask = dom[pick]
        while mask:
            bit = mask & -mask
            mask ^= bit
            cost = sum(1 for peer in peers[pick] if dom[peer] & bit)
            candidates.append((cost, bit))
        candidates.sort()
        for _, bit in candidates:
            branch = dom[:]
            branch[pick] = bit
            solved = search(branch)
            if solved is not None:
                return solved
        return None

    result = search(domains)
    return [LOWBIT[mask] for mask in result]


def run_batch(text):
    numbers = list(map(int, text.split()))
    pos = 0
    total = numbers[pos]
    pos += 1
    out_lines = []
    for _ in range(total):
        n, k = numbers[pos], numbers[pos + 1]
        pos += 2
        givens = numbers[pos:pos + n * n]
        pos += n * n
        inequalities = []
        for _ in range(k):
            r1, c1, r2, c2 = numbers[pos:pos + 4]
            pos += 4
            inequalities.append((r1 * n + c1, r2 * n + c2))
        grid = solve(n, givens, inequalities)
        for r in range(n):
            out_lines.append(" ".join(str(grid[r * n + c]) for c in range(n)))
    return "\n".join(out_lines) + "\n"


def main(argv):
    if len(argv) == 3:
        source, target = Path(argv[1]), Path(argv[2])
        target.write_text(run_batch(source.read_text()), encoding="utf-8")
        return
    inputs = sorted(Path("/input").glob("*.in"))
    source = inputs[0]
    target = Path("/output") / (source.stem + ".out")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(run_batch(source.read_text()), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
