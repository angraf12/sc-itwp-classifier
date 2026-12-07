"""Typically developing (TD) reference curves: load, check, save and build.

The classifier needs, for each of the 101 points of the gait cycle, the TD mean
and standard deviation of the sagittal ankle angle (deg) and the internal ankle
moment (Nm/kg). Two file formats are read:

* CSV (recommended): columns percent, angle_mean, angle_sd, moment_mean,
  moment_sd, one row per percent 0..100.
* GCD (Vicon Polygon/legacy): blocks headed "!DorsiPlanFlex" and
  "!DorsiPlanFlexMoment", each followed by 101 rows of "mean sd".

``build_norms`` makes a CSV norm file from your own TD curves. See docs/norms.md.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

ANGLE_KEY = "DorsiPlanFlex"
MOMENT_KEY = "DorsiPlanFlexMoment"
CSV_COLUMNS = ("percent", "angle_mean", "angle_sd", "moment_mean", "moment_sd")


class NormError(ValueError):
    pass


def check_norms(norm: dict) -> dict:
    """Raise NormError unless both curves are finite (101, 2) arrays with SD > 0."""
    for key in (ANGLE_KEY, MOMENT_KEY):
        if key not in norm:
            raise NormError(f"norms are missing {key}")
        arr = np.asarray(norm[key], dtype=float)
        if arr.shape != (101, 2):
            raise NormError(f"{key} must be 101 rows of mean and SD, got shape {arr.shape}")
        if not np.all(np.isfinite(arr)):
            raise NormError(f"{key} has non-finite values")
        if np.any(arr[:, 1] <= 0):
            raise NormError(f"{key} has an SD of zero or less")
        norm[key] = arr
    return norm


def load_gcd(path: str | Path) -> dict:
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    out: dict = {}
    for index, line in enumerate(lines):
        if not line.startswith("!"):
            continue
        name = line[1:].split()[0] if line[1:].split() else ""
        if name in (ANGLE_KEY, MOMENT_KEY):
            rows = lines[index + 1:index + 102]
            try:
                out[name] = np.array([[float(v) for v in row.split()[:2]] for row in rows])
            except ValueError as exc:
                raise NormError(f"{path}: could not read the {name} block") from exc
    return check_norms(out)


def load_csv(path: str | Path) -> dict:
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = set(CSV_COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise NormError(f"{path}: missing columns {sorted(missing)}")
        rows = sorted(reader, key=lambda r: float(r["percent"]))
    if [float(r["percent"]) for r in rows] != [float(p) for p in range(101)]:
        raise NormError(f"{path}: percent must run 0..100 with one row each")
    norm = {
        ANGLE_KEY: np.array([[float(r["angle_mean"]), float(r["angle_sd"])] for r in rows]),
        MOMENT_KEY: np.array([[float(r["moment_mean"]), float(r["moment_sd"])] for r in rows]),
    }
    return check_norms(norm)


def load_norms(path: str | Path) -> dict:
    """Load a CSV or GCD norm file (chosen by extension)."""
    suffix = Path(path).suffix.lower()
    if suffix == ".gcd":
        return load_gcd(path)
    if suffix == ".csv":
        return load_csv(path)
    raise NormError(f"{path}: norm files must be .csv or .gcd")


def save_csv(norm: dict, path: str | Path) -> None:
    norm = check_norms(norm)
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for p in range(101):
            writer.writerow([p, *(f"{v:.6g}" for v in norm[ANGLE_KEY][p]),
                             *(f"{v:.6g}" for v in norm[MOMENT_KEY][p])])


def build_norms(angles: np.ndarray, moments: np.ndarray) -> dict:
    """Mean and sample SD (ddof=1) at each point across TD curves.

    angles, moments: (n_curves, 101) arrays, one row per TD limb (average each
    limb's cycles first so that every limb counts once).
    """
    angles = np.asarray(angles, dtype=float)
    moments = np.asarray(moments, dtype=float)
    if angles.ndim != 2 or angles.shape[1] != 101 or angles.shape != moments.shape:
        raise NormError("angles and moments must both be (n_curves, 101)")
    if angles.shape[0] < 2:
        raise NormError("need at least two TD curves")
    return check_norms({
        ANGLE_KEY: np.column_stack((angles.mean(0), angles.std(0, ddof=1))),
        MOMENT_KEY: np.column_stack((moments.mean(0), moments.std(0, ddof=1))),
    })
