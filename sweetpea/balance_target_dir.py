#!/usr/bin/env python3
"""Balance up/down target directions in the switching pools by editing the CSVs.

The switching designs cross response_transition (does the direction repeat?) but not
target_dir itself, so a block can hold anywhere from 38 to 59 'up' trials of 96. This
script brings every block to 48/48 without re-running SweetPea.

Method: flip the direction of every trial in a stretch i..j. Inside the stretch both
neighbours flip, so their response transition is unchanged; only the transitions at the
two edges (trial i and trial j+1) toggle. A stretch is used only when those two trials
share every other primary-crossing factor (task transition, hand transition, congruency,
and coherence in basic switching) and one is a response repeat while the other is a
switch. The toggles then swap them, and every cell of the primary crossing keeps its
count. Task, hand, coherence and congruency are untouched (the client derives the
distractor direction from target_dir and congruency), so the secondary crossing and the
run limits on task and hand still hold. The shortest stretch that most reduces
|up - down| is applied, repeatedly, until the block is within one trial of even.

Each edited block is checked against its original primary-crossing counts before it is
written. Only target_dir and response_transition change. The edit is deterministic, so
the basic-switching A and B files, which hold the same sequences, stay identical.

Usage:
    python sweetpea/balance_target_dir.py [--dry-run] [--scheme fourcue_cse]
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEQ_DIRS = {"fourcue": "sequences_fourcue", "fourcue_cse": "sequences_fourcue_cse"}
CELL = {
    "cp_taskswitch": ["task_transition", "hand_transition", "congruency", "target_coh_level"],
    "cp_taskswitch_asym": ["task_transition", "hand_transition", "congruency"],
}
FLIP = {"left": "right", "right": "left"}  # 'left' = up, 'right' = down under fourcue


def transitions(dirs):
    return ["First"] + ["Repeat" if a == b else "Switch" for a, b in zip(dirs, dirs[1:])]


def crossing(rows, dirs, cell):
    rt = transitions(dirs)
    return Counter(tuple(rows[k][c] for c in cell) + (rt[k],) for k in range(1, len(rows)))


def balance(rows, cell):
    dirs = [r["target_dir"] for r in rows]
    n = len(dirs)
    key = [tuple(r[c] for c in cell) for r in rows]
    while True:
        imbalance = 2 * dirs.count("left") - n
        if abs(imbalance) <= 1:
            return dirs
        rt = transitions(dirs)
        best = None
        for i in range(1, n - 1):
            for j in range(i, n - 1):
                if key[i] != key[j + 1] or rt[i] == rt[j + 1]:
                    continue
                seg = dirs[i : j + 1]
                after = abs(imbalance + 2 * (seg.count("right") - seg.count("left")))
                if after < abs(imbalance) and (best is None or (after, j - i) < best[:2]):
                    best = (after, j - i, i, j)
        if best is None:
            return dirs
        _, _, i, j = best
        dirs[i : j + 1] = [FLIP[d] for d in dirs[i : j + 1]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scheme", choices=list(SEQ_DIRS), default="fourcue_cse")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    for path in sorted((ROOT / SEQ_DIRS[args.scheme]).glob("cp_taskswitch*_s*.csv")):
        eol = "\r\n" if b"\r\n" in path.read_bytes()[:200] else "\n"
        with path.open(newline="") as f:
            reader = csv.DictReader(f)
            fields, rows = reader.fieldnames, list(reader)
        cell = CELL[rows[0]["block_id"]]
        before = [r["target_dir"] for r in rows]
        dirs = balance(rows, cell)
        if dirs == before:
            continue
        if crossing(rows, dirs, cell) != crossing(rows, before, cell):
            raise SystemExit(f"{path.name}: primary crossing changed; nothing written")
        rt = transitions(dirs)
        for k, r in enumerate(rows):
            r["target_dir"] = dirs[k]
            r["response_transition"] = rt[k]
        changed = sum(a != b for a, b in zip(before, dirs))
        ups = (before.count("left"), dirs.count("left"))
        print(f"{path.name}: up {ups[0]} -> {ups[1]} of {len(rows)}, {changed} trials flipped")
        if not args.dry_run:
            with path.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fields, lineterminator=eol)
                w.writeheader()
                w.writerows(rows)


if __name__ == "__main__":
    main()
