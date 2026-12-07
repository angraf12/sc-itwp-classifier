"""Read gait cycles from CSV files or a Moveshelf export.

Every reader yields ``Cycle`` objects: one limb's gait cycle with 101-point
ankle angle and moment curves and the three events the classifier needs.
C3D files are read by ``sc_itwp.c3d``.
"""
from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SIDES = {"L": "Left", "R": "Right"}


class InputError(ValueError):
    pass


@dataclass
class Cycle:
    trial: str
    side: str                      # "L" or "R"
    angle: np.ndarray              # (101,) deg, dorsiflexion positive
    moment: np.ndarray             # (101,) Nm/kg, internal, plantarflexor positive
    foot_off: float                # % of cycle
    opp_foot_off: float            # % of cycle
    opp_foot_strike: float         # % of cycle
    subject: str = ""
    session: str = ""
    cycle: int = 1
    extra: dict = field(default_factory=dict)

    def events_for_classifier(self) -> tuple[int, tuple[int, int] | None]:
        """Round events to whole percent; None for single-limb support if unusable."""
        fo = int(round(self.foot_off))
        ofo, ofs = int(round(self.opp_foot_off)), int(round(self.opp_foot_strike))
        sls = (ofo, ofs) if (0 <= ofo < ofs <= 100 and ofs - ofo >= 3) else None
        return fo, sls

    def problems(self) -> list[str]:
        out = []
        for name in ("angle", "moment"):
            arr = getattr(self, name)
            if arr.shape != (101,):
                out.append(f"{name} has {arr.size} points, expected 101")
            elif not np.all(np.isfinite(arr)):
                out.append(f"{name} has missing values")
        for name in ("foot_off", "opp_foot_off", "opp_foot_strike"):
            v = getattr(self, name)
            if not (isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 100):
                out.append(f"{name} must be a percent of the gait cycle (0-100)")
        if not out:
            if not 0 <= self.opp_foot_off < self.opp_foot_strike <= 100:
                out.append("opposite foot off must come before opposite foot strike")
            elif self.opp_foot_strike - self.opp_foot_off < 3:
                out.append("single-limb support is shorter than 3% of the cycle")
        return out


# ------------------------------------------------------------------ CSV

CURVE_COLUMNS = ("trial", "side", "percent", "ankle_angle", "ankle_moment")
EVENT_COLUMNS = ("trial", "side", "foot_off", "opp_foot_off", "opp_foot_strike")


def _side(value: str) -> str:
    v = value.strip().upper()[:1]
    if v not in SIDES:
        raise InputError(f"side must be L/R or Left/Right, got {value!r}")
    return v


def _read(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise InputError(f"{path}: missing columns {sorted(missing)}")
        return list(reader)


def read_csv(curves_path: str | Path, events_path: str | Path) -> list[Cycle]:
    """Long-format curves CSV plus one-row-per-cycle events CSV.

    Optional columns in either file: subject, session, cycle (default 1).
    """
    curves: dict[tuple, dict[int, tuple[float, float]]] = defaultdict(dict)
    meta: dict[tuple, dict] = {}
    for row in _read(Path(curves_path), CURVE_COLUMNS):
        key = (row.get("subject", ""), row.get("session", ""), row["trial"],
               _side(row["side"]), int(row.get("cycle") or 1))
        p = float(row["percent"])
        if p != int(p) or not 0 <= p <= 100:
            raise InputError(f"{curves_path}: percent must be whole numbers 0..100, got {row['percent']}")
        curves[key][int(p)] = (float(row["ankle_angle"]), float(row["ankle_moment"]))
    cycles = []
    for row in _read(Path(events_path), EVENT_COLUMNS):
        key = (row.get("subject", ""), row.get("session", ""), row["trial"],
               _side(row["side"]), int(row.get("cycle") or 1))
        if key not in curves:
            raise InputError(f"{events_path}: no curves for {key}")
        pts = curves[key]
        if sorted(pts) != list(range(101)):
            raise InputError(f"{curves_path}: {key} needs exactly 101 points (0..100)")
        arr = np.array([pts[p] for p in range(101)])
        cycles.append(Cycle(trial=key[2], side=key[3], angle=arr[:, 0], moment=arr[:, 1],
                            foot_off=float(row["foot_off"]),
                            opp_foot_off=float(row["opp_foot_off"]),
                            opp_foot_strike=float(row["opp_foot_strike"]),
                            subject=key[0], session=key[1], cycle=key[4]))
        meta[key] = True
    unmatched = set(curves) - set(meta)
    if unmatched:
        raise InputError(f"{curves_path}: curves without events for {sorted(unmatched)[:3]}")
    return cycles


# ------------------------------------------------------------------ Moveshelf

_MS_FILE = re.compile(r"^(?P<stem>.+?)_(?P<kind>angles_normalized|moments_normalized|event)\.json$")


def _ms_signal(obj: dict, label: str, unit: str) -> np.ndarray:
    matches = [s for s in obj.get("data", []) if isinstance(s, dict) and s.get("label") == label]
    if len(matches) != 1:
        raise InputError(f"signal {label} missing or duplicated")
    sig = matches[0]
    if sig.get("unit") != unit:
        raise InputError(f"{label} unit is {sig.get('unit')!r}, expected {unit!r}")
    values = sig.get("values", [])
    if len(values) != 101 or [v.get("perc") for v in values] != list(range(101)):
        raise InputError(f"{label} must have 101 points at perc 0..100")
    out = []
    for v in values:
        keys = [k for k in v if k != "perc"]
        if len(keys) != 1:
            raise InputError(f"{label}: expected one value per point")
        out.append(float(v[keys[0]]))
    return np.array(out)


def _ms_events(obj: dict, side_name: str) -> tuple[float, float, float]:
    vals = []
    for name, opposite in (("Foot Off", False), ("Foot Off", True), ("Foot Strike", True)):
        m = [e for e in obj.get("events", []) if isinstance(e, dict) and e.get("name") == name
             and e.get("opposite") is opposite and e.get("context") == side_name]
        if len(m) != 1:
            raise InputError(f"{side_name}: event {name} (opposite={opposite}) missing or duplicated")
        vals.append(float(m[0]["perc"]))
    return vals[0], vals[1], vals[2]


def read_moveshelf(folder: str | Path) -> tuple[list[Cycle], list[str]]:
    """Read every trial in a Moveshelf export folder (searched recursively).

    Each trial needs <stem>_angles_normalized.json, <stem>_moments_normalized.json
    and <stem>_event.json. Returns (cycles, skipped-trial messages).
    """
    files: dict[tuple[Path, str], dict[str, Path]] = defaultdict(dict)
    for path in sorted(Path(folder).rglob("*.json")):
        m = _MS_FILE.match(path.name)
        if m:
            files[(path.parent, m["stem"])][m["kind"]] = path
    cycles, skipped = [], []
    for (parent, stem), kinds in sorted(files.items()):
        trial = stem.strip("_") or stem
        if set(kinds) != {"angles_normalized", "moments_normalized", "event"}:
            skipped.append(f"{parent.name}/{trial}: missing {sorted({'angles_normalized', 'moments_normalized', 'event'} - set(kinds))}")
            continue
        try:
            ang = json.loads(kinds["angles_normalized"].read_text(encoding="utf-8-sig"))
            mom = json.loads(kinds["moments_normalized"].read_text(encoding="utf-8-sig"))
            ev = json.loads(kinds["event"].read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            skipped.append(f"{parent.name}/{trial}: unreadable ({exc})")
            continue
        for side, side_name in SIDES.items():
            try:
                angle = _ms_signal(ang, f"{side_name}DorsiPlanFlex", "deg")
                moment = _ms_signal(mom, f"{side_name}DorsiPlanFlexMoment", "Nm/kg")
                fo, ofo, ofs = _ms_events(ev, side_name)
            except InputError as exc:
                skipped.append(f"{parent.name}/{trial} {side}: {exc}")
                continue
            cycles.append(Cycle(trial=trial, side=side, angle=angle, moment=moment,
                                foot_off=fo, opp_foot_off=ofo, opp_foot_strike=ofs,
                                session=parent.name))
    return cycles, skipped
