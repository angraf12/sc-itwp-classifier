"""Command line: sc-itwp <command> ...

  classify-csv        curves CSV + events CSV
  classify-c3d        processed C3D files (needs ezc3d)
  classify-moveshelf  a Moveshelf export folder
  build-norms         make a norm file from your own typically developing curves
  convert-norms       convert a .gcd norm file to the CSV format

Run "sc-itwp <command> -h" for the options of each command.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from importlib import resources
from pathlib import Path

import numpy as np

from . import __version__
from .classifier import RULE_SET_VERSION, classify_detail
from .inputs import Cycle, InputError, read_csv, read_moveshelf
from .limb import modal_level
from .norms import NormError, build_norms, load_norms, save_csv

TRIAL_COLUMNS = ("subject", "session", "trial", "side", "cycle", "level", "first_rocker",
                 "sub_a", "sub_b", "sub_c", "sub_d", "abnormal", "pf_bias", "double_bump",
                 "foot_off", "opp_foot_off", "opp_foot_strike", "status")
LIMB_COLUMNS = ("subject", "session", "side", "n_classified", "level", "tie", "trial_levels")
PACKAGED_NORMS = "shriners_td_all_ages.csv"


def _norms(path: str | None) -> dict:
    if path:
        return load_norms(path)
    ref = resources.files("sc_itwp").joinpath("data", PACKAGED_NORMS)
    if not ref.is_file():
        raise NormError("no --norms file given and the Shriners Children's norms are not "
                        "packaged in this install; see docs/norms.md")
    with resources.as_file(ref) as p:
        return load_norms(p)


def _warn_conventions(cycles: list[Cycle]) -> list[str]:
    """Flag likely sign or unit problems from the cohort of cycles."""
    good = [c for c in cycles if not c.problems()]
    if not good:
        return []
    peak = np.median([c.moment[10:61].max() for c in good])
    trough = np.median([c.moment[10:61].min() for c in good])
    out = []
    if np.median([np.abs(c.moment).max() for c in good]) > 20:
        out.append("ankle moments look like Nmm/kg, not Nm/kg (use --moment-scale 0.001)")
    elif abs(trough) > abs(peak):
        out.append("the stance ankle moment is mostly negative; the classifier expects the "
                   "plantarflexor moment to be positive (try --moment-sign -1)")
    return out


def classify_cycles(cycles: list[Cycle], norm: dict) -> list[dict]:
    rows = []
    for c in cycles:
        base = {"subject": c.subject, "session": c.session, "trial": c.trial, "side": c.side,
                "cycle": c.cycle, "foot_off": f"{c.foot_off:.1f}",
                "opp_foot_off": f"{c.opp_foot_off:.1f}", "opp_foot_strike": f"{c.opp_foot_strike:.1f}"}
        problems = c.problems()
        if problems:
            rows.append({**base, "level": "", "status": "skipped: " + "; ".join(problems)})
            continue
        fo, sls = c.events_for_classifier()
        d = classify_detail(c.angle, c.moment, norm, fo, sls)
        rows.append({**base, **{k: ("" if v is None else v) for k, v in d.items()}, "status": "ok"})
    return rows


def limb_rows(trial_rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[str]] = defaultdict(list)
    for r in trial_rows:
        key = (r["subject"], r["session"], r["side"])
        groups.setdefault(key, [])
        if r["level"]:
            groups[key].append(r["level"])
    out = []
    for (subject, session, side), levels in sorted(groups.items()):
        level, tie = modal_level(levels)
        out.append({"subject": subject, "session": session, "side": side,
                    "n_classified": len(levels), "level": level or "", "tie": tie if level else "",
                    "trial_levels": " ".join(levels)})
    return out


def _write(path: str | None, columns: tuple[str, ...], rows: list[dict]) -> None:
    handle = open(path, "w", newline="", encoding="utf-8") if path else sys.stdout
    try:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    finally:
        if path:
            handle.close()


def _finish(cycles: list[Cycle], notes: list[str], args) -> int:
    norm = _norms(args.norms)
    for msg in notes + _warn_conventions(cycles):
        print(f"note: {msg}", file=sys.stderr)
    rows = classify_cycles(cycles, norm)
    _write(args.out, TRIAL_COLUMNS, rows)
    if args.limb_out:
        _write(args.limb_out, LIMB_COLUMNS, limb_rows(rows))
    ok = sum(r["status"] == "ok" for r in rows)
    print(f"classified {ok} of {len(rows)} limb cycles (rule set {RULE_SET_VERSION})", file=sys.stderr)
    return 0 if ok else 1


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--norms", help="norm file (.csv or .gcd); default: packaged Shriners Children's norms")
    p.add_argument("--out", help="trial-level CSV (default: print to the screen)")
    p.add_argument("--limb-out", help="also write one modal level per limb to this CSV")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sc-itwp", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version",
                    version=f"sc-itwp {__version__} (rule set {RULE_SET_VERSION})")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("classify-csv", help="classify from curves and events CSV files")
    p.add_argument("--curves", required=True)
    p.add_argument("--events", required=True)
    _add_common(p)

    p = sub.add_parser("classify-c3d", help="classify processed C3D files")
    p.add_argument("files", nargs="+")
    p.add_argument("--angle-label", default="{side}AnkleAngles")
    p.add_argument("--moment-label", default="{side}AnkleMoment")
    p.add_argument("--angle-component", type=int, default=0)
    p.add_argument("--moment-component", type=int, default=0)
    p.add_argument("--angle-sign", type=float, default=1.0)
    p.add_argument("--moment-sign", type=float, default=1.0)
    p.add_argument("--moment-scale", type=float, default=None,
                   help="multiply moments by this (default: from the file's units)")
    p.add_argument("--cycles", choices=("first", "all"), default="first")
    _add_common(p)

    p = sub.add_parser("classify-moveshelf", help="classify a Moveshelf export folder")
    p.add_argument("folder")
    _add_common(p)

    p = sub.add_parser("build-norms", help="build a norm CSV from typically developing curves")
    p.add_argument("--curves", required=True, help="curves CSV in the same format as classify-csv")
    p.add_argument("--per", choices=("limb", "cycle"), default="limb",
                   help="average each limb's cycles first (default) or use every cycle")
    p.add_argument("--out", required=True)

    p = sub.add_parser("convert-norms", help="convert a .gcd norm file to CSV")
    p.add_argument("gcd")
    p.add_argument("out")

    args = ap.parse_args(argv)
    try:
        if args.command == "classify-csv":
            return _finish(read_csv(args.curves, args.events), [], args)
        if args.command == "classify-moveshelf":
            cycles, skipped = read_moveshelf(args.folder)
            return _finish(cycles, [f"skipped {s}" for s in skipped], args)
        if args.command == "classify-c3d":
            from .c3d import C3DOptions, read_c3d
            opts = C3DOptions(args.angle_label, args.moment_label, args.angle_component,
                              args.moment_component, args.angle_sign, args.moment_sign,
                              args.moment_scale, args.cycles)
            cycles, notes = [], []
            for f in args.files:
                try:
                    cs, ns = read_c3d(f, opts)
                except InputError as exc:
                    notes.append(str(exc))
                    continue
                cycles += cs
                notes += ns
            return _finish(cycles, notes, args)
        if args.command == "build-norms":
            return _build_norms(args)
        if args.command == "convert-norms":
            save_csv(load_norms(args.gcd), args.out)
            return 0
    except (InputError, NormError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


def _build_norms(args) -> int:
    curves: dict[tuple, dict[int, tuple[float, float]]] = defaultdict(dict)
    with open(args.curves, encoding="utf-8-sig", newline="") as handle:
        for r in csv.DictReader(handle):
            key = (r.get("subject", ""), r.get("session", ""), r["trial"], r["side"].strip().upper()[:1],
                   r.get("cycle") or "1")
            curves[key][int(float(r["percent"]))] = (float(r["ankle_angle"]), float(r["ankle_moment"]))
    groups: dict[tuple, list[np.ndarray]] = defaultdict(list)
    for key, pts in curves.items():
        if sorted(pts) != list(range(101)):
            raise InputError(f"{key}: needs 101 points (0..100)")
        arr = np.array([pts[p] for p in range(101)])
        if not np.all(np.isfinite(arr)):
            continue
        group = (key[0] or key[2], key[3]) if args.per == "limb" else key
        groups[group].append(arr)
    stacked = np.array([np.mean(v, axis=0) for v in groups.values()])
    norm = build_norms(stacked[:, :, 0], stacked[:, :, 1])
    save_csv(norm, args.out)
    print(f"built norms from {len(groups)} {'limbs' if args.per == 'limb' else 'cycles'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
