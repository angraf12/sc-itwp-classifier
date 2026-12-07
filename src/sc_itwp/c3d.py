"""Gait cycles from processed C3D files (for example Vicon Nexus output).

The C3D file must already contain modelled ankle angles and ankle moments (from
Plug-in Gait, the Conventional Gait Model, the Shriners Children's Gait Model
or a similar model) and foot-strike / foot-off events for both sides. This
module cuts each limb's gait cycles from foot strike to the next foot strike of
the same side, time-normalizes them to 101 points, and expresses the three
events the classifier needs as a percent of the cycle.

Requires the optional dependency ``ezc3d`` (pip install "sc-itwp-classifier[c3d]").
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .inputs import Cycle, InputError

SIDE_LETTERS = {"Left": "L", "Right": "R"}


@dataclass(frozen=True)
class C3DOptions:
    angle_label: str = "{side}AnkleAngles"     # {side} is replaced by L or R
    moment_label: str = "{side}AnkleMoment"
    angle_component: int = 0                    # 0 = X = sagittal (dorsi/plantarflexion)
    moment_component: int = 0
    angle_sign: float = 1.0                     # use -1 if plantarflexion is positive in your model
    moment_sign: float = 1.0                    # use -1 if the plantarflexor moment is negative
    moment_scale: float | None = None           # None = from POINT:MOMENT_UNITS (Nmm/kg -> /1000)
    cycles: str = "first"                       # "first" or "all" complete cycles per side


def _normalize(series: np.ndarray, start: float, stop: float) -> np.ndarray:
    """Resample series (indexed by frame) between fractional frames start..stop to 101 points."""
    frames = np.arange(len(series))
    xi = np.linspace(start, stop, 101)
    lo, hi = int(np.floor(start)), int(np.ceil(stop))
    if lo < 0 or hi >= len(series):
        return np.full(101, np.nan)
    window = series[lo:hi + 1]
    if not np.all(np.isfinite(window)):
        return np.full(101, np.nan)
    return np.interp(xi, frames, series)


def cycles_from_arrays(trial: str, angles: dict[str, np.ndarray], moments: dict[str, np.ndarray],
                       events: list[tuple[str, str, float]], cycles: str = "first") -> list[Cycle]:
    """Cut and normalize cycles.

    angles, moments: {"L": series, "R": series}, one value per frame (NaN = missing).
    events: (label, context, frame) with label "Foot Strike" or "Foot Off",
            context "Left" or "Right", and a fractional frame index into the series.
    """
    by = {(lab, ctx): sorted(f for l, c, f in events if l == lab and c == ctx)
          for lab in ("Foot Strike", "Foot Off") for ctx in ("Left", "Right")}
    out: list[Cycle] = []
    for ctx, side in SIDE_LETTERS.items():
        opp = "Right" if ctx == "Left" else "Left"
        strikes = by[("Foot Strike", ctx)]
        n = 0
        for fs1, fs2 in zip(strikes, strikes[1:]):
            fo = [f for f in by[("Foot Off", ctx)] if fs1 < f < fs2]
            ofo = [f for f in by[("Foot Off", opp)] if fs1 < f < fs2]
            ofs = [f for f in by[("Foot Strike", opp)] if (ofo and ofo[0] < f < fs2)]
            if not (fo and ofo and ofs):
                continue
            pct = lambda f: 100.0 * (f - fs1) / (fs2 - fs1)  # noqa: E731
            n += 1
            out.append(Cycle(trial=trial, side=side,
                             angle=_normalize(angles[side], fs1, fs2),
                             moment=_normalize(moments[side], fs1, fs2),
                             foot_off=pct(fo[0]), opp_foot_off=pct(ofo[0]),
                             opp_foot_strike=pct(ofs[0]), cycle=n))
            if cycles == "first":
                break
    return out


def read_c3d(path: str | Path, opts: C3DOptions = C3DOptions()) -> tuple[list[Cycle], list[str]]:
    """Return (cycles, notes) for one C3D file."""
    try:
        import ezc3d
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise InputError('reading C3D files needs ezc3d: pip install "sc-itwp-classifier[c3d]"') from exc
    path = Path(path)
    c = ezc3d.c3d(str(path))
    point = c["parameters"]["POINT"]
    labels = list(point["LABELS"]["value"])
    for extra in ("LABELS2", "LABELS3"):
        if extra in point:
            labels += list(point[extra]["value"])
    labels = [lab.strip() for lab in labels]
    data = np.array(c["data"]["points"][:3], dtype=float)          # (3, n_points, n_frames)
    resid = c["data"]["meta_points"]["residuals"][0] if "meta_points" in c["data"] else None
    rate = float(c["header"]["points"]["frame_rate"])
    first = int(c["header"]["points"]["first_frame"])              # 0-based in ezc3d

    notes: list[str] = []
    scale = opts.moment_scale
    if scale is None:
        units = point.get("MOMENT_UNITS", {}).get("value", [""])
        units = units[0] if len(units) else ""
        scale = 0.001 if "nmm" in str(units).lower() else 1.0
        if scale != 1.0:
            notes.append(f"{path.name}: moments in {units}, converted to Nm/kg")

    def series(template: str, side: str, comp: int, sign: float, mult: float) -> np.ndarray:
        name = template.format(side=side)
        if name not in labels:
            raise InputError(f"{path.name}: no point labelled {name!r} (use --angle-label/--moment-label)")
        i = labels.index(name)
        s = data[comp, i, :].copy()
        missing = np.all(data[:, i, :] == 0, axis=0)
        if resid is not None:
            missing |= resid[i, :] < 0
        s[missing] = np.nan
        return sign * mult * s

    angles = {s: series(opts.angle_label, s, opts.angle_component, opts.angle_sign, 1.0) for s in "LR"}
    moments = {s: series(opts.moment_label, s, opts.moment_component, opts.moment_sign, scale)
               for s in "LR"}

    ev = c["parameters"].get("EVENT", {})
    if "LABELS" not in ev or "TIMES" not in ev:
        raise InputError(f"{path.name}: no events; mark foot strike and foot off on both sides")
    times = np.array(ev["TIMES"]["value"], dtype=float)
    times = 60.0 * times[0] + times[1] if times.ndim == 2 else times
    events = []
    for lab, ctx, t in zip(ev["LABELS"]["value"], ev["CONTEXTS"]["value"], times):
        lab, ctx = lab.strip(), ctx.strip()
        if lab in ("Foot Strike", "Foot Off") and ctx in SIDE_LETTERS:
            events.append((lab, ctx, t * rate - first))
    cycles = cycles_from_arrays(path.stem, angles, moments, events, opts.cycles)
    if not cycles:
        notes.append(f"{path.name}: no complete cycle (needs foot strike, foot off, opposite foot off, "
                     "opposite foot strike and the next foot strike on the same side)")
    return cycles, notes
