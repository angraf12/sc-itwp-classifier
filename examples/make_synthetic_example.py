"""Write the synthetic example files in examples/synthetic/.

Everything here is invented: smooth made-up curves shaped so that each of the
six SC-ITWp levels appears once, and made-up "norms". They exist only to show
the file formats and to test the software. Do not use the synthetic norms for
real classification.

    python examples/make_synthetic_example.py
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "synthetic"
P = np.arange(101)
FOOT_OFF, OPP_FO, OPP_FS = 60.0, 12.0, 50.0


def bump(center: float, width: float, height: float) -> np.ndarray:
    return height * np.exp(-0.5 * ((P - center) / width) ** 2)


# Invented typical curves: ankle angle (deg, dorsiflexion +) and internal moment (Nm/kg, plantarflexor +).
TD_ANGLE = -2 + bump(5, 3, -4) + bump(45, 12, 12) + bump(65, 5, -20) + bump(85, 10, 4)
TD_MOMENT = bump(5, 2.5, -0.15) + bump(47, 9, 1.35) * (P <= FOOT_OFF)
TD_ANGLE_SD = np.full(101, 4.0)
TD_MOMENT_SD = np.full(101, 0.15)


def limb(level: str) -> tuple[np.ndarray, np.ndarray]:
    angle, moment = TD_ANGLE.copy(), TD_MOMENT.copy()
    no_rocker = bump(5, 2.5, 0.20)                 # cancels the loading-response dorsiflexor moment
    low_stance = bump(25, 10, -12) * (P <= FOOT_OFF)  # angle below typical range in stance
    if level == "2a":
        angle += low_stance
    elif level == "2b":
        moment += no_rocker
    elif level == "3":
        moment += no_rocker
        angle += low_stance
    elif level in ("4a", "4b"):
        angle = np.full(101, -22.0) + bump(80, 10, 6)
        early, late = (0.7, 1.1) if level == "4a" else (1.1, 0.7)
        moment = (bump(12, 4, early) + bump(45, 8, late)) * (P <= FOOT_OFF)
    return angle, moment


SUBJECTS = {"SYN01": ("1", "2a"), "SYN02": ("2b", "3"), "SYN03": ("4a", "4b")}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(2026)
    curves = [("subject", "session", "trial", "side", "percent", "ankle_angle", "ankle_moment")]
    events = [("subject", "session", "trial", "side", "foot_off", "opp_foot_off", "opp_foot_strike")]
    for subject, (left, right) in SUBJECTS.items():
        for t in range(1, 4):
            trial = f"{subject}_Walk{t:02d}"
            for side, level in (("L", left), ("R", right)):
                angle, moment = limb(level)
                angle = angle + np.convolve(rng.normal(0, 0.3, 101), np.ones(9) / 9, "same")
                moment = moment + np.convolve(rng.normal(0, 0.01, 101), np.ones(9) / 9, "same")
                for p in P:
                    curves.append((subject, "S1", trial, side, int(p), f"{angle[p]:.3f}", f"{moment[p]:.4f}"))
                events.append((subject, "S1", trial, side, FOOT_OFF, OPP_FO, OPP_FS))
    for name, rows in (("curves.csv", curves), ("events.csv", events)):
        with (OUT / name).open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows(rows)
    with (OUT / "synthetic_norms.csv").open("w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle)
        w.writerow(("percent", "angle_mean", "angle_sd", "moment_mean", "moment_sd"))
        for p in P:
            w.writerow((int(p), f"{TD_ANGLE[p]:.3f}", TD_ANGLE_SD[p], f"{TD_MOMENT[p]:.4f}", TD_MOMENT_SD[p]))
    print(f"wrote {OUT}/curves.csv, events.csv, synthetic_norms.csv")


if __name__ == "__main__":
    main()
