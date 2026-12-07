"""Norm files, CSV and Moveshelf readers, C3D cycles and the command line (synthetic data only)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from sc_itwp import cli
from sc_itwp.c3d import cycles_from_arrays
from sc_itwp.inputs import InputError, read_csv, read_moveshelf
from sc_itwp.norms import NormError, build_norms, load_norms, save_csv

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "synthetic"
EXPECTED = {("SYN01", "L"): "1", ("SYN01", "R"): "2a", ("SYN02", "L"): "2b",
            ("SYN02", "R"): "3", ("SYN03", "L"): "4a", ("SYN03", "R"): "4b"}


def test_norm_formats_round_trip(tmp_path):
    gcd = tmp_path / "n.GCD"
    gcd.write_text("!DorsiPlanFlex 10\n" + "1 2\n" * 101 + "!DorsiPlanFlexMoment 10\n" + "0.5 0.1\n" * 101)
    norm = load_norms(gcd)
    save_csv(norm, tmp_path / "n.csv")
    again = load_norms(tmp_path / "n.csv")
    np.testing.assert_allclose(again["DorsiPlanFlex"], np.tile([1, 2], (101, 1)))
    np.testing.assert_allclose(again["DorsiPlanFlexMoment"], np.tile([0.5, 0.1], (101, 1)))


def test_bad_norms_are_rejected(tmp_path):
    gcd = tmp_path / "bad.gcd"
    gcd.write_text("!DorsiPlanFlex\n" + "1 0\n" * 101 + "!DorsiPlanFlexMoment\n" + "0 1\n" * 101)
    with pytest.raises(NormError, match="SD of zero"):
        load_norms(gcd)
    with pytest.raises(NormError):
        build_norms(np.zeros((1, 101)), np.zeros((1, 101)))


def test_build_norms_mean_and_sample_sd():
    a = np.vstack([np.zeros(101), np.full(101, 2.0)])
    norm = build_norms(a, a + 1)
    np.testing.assert_allclose(norm["DorsiPlanFlex"][:, 0], 1.0)
    np.testing.assert_allclose(norm["DorsiPlanFlex"][:, 1], np.sqrt(2))


def test_example_csv_gives_all_six_levels():
    norm = load_norms(EX / "synthetic_norms.csv")
    rows = cli.classify_cycles(read_csv(EX / "curves.csv", EX / "events.csv"), norm)
    assert all(r["status"] == "ok" for r in rows)
    limbs = {(r["subject"], r["side"]): r["level"] for r in cli.limb_rows(rows)}
    assert limbs == EXPECTED


def test_csv_needs_101_points(tmp_path):
    curves = tmp_path / "c.csv"
    events = tmp_path / "e.csv"
    curves.write_text("trial,side,percent,ankle_angle,ankle_moment\n" +
                      "".join(f"T1,L,{p},0,0\n" for p in range(100)))
    events.write_text("trial,side,foot_off,opp_foot_off,opp_foot_strike\nT1,L,60,10,50\n")
    with pytest.raises(InputError, match="101 points"):
        read_csv(curves, events)


def test_bad_events_are_skipped_not_guessed():
    norm = load_norms(EX / "synthetic_norms.csv")
    cyc = read_csv(EX / "curves.csv", EX / "events.csv")[0]
    cyc.opp_foot_strike = cyc.opp_foot_off + 1
    row = cli.classify_cycles([cyc], norm)[0]
    assert row["level"] == "" and row["status"].startswith("skipped")


def _moveshelf_trial(folder: Path, stem: str, angle: np.ndarray, moment: np.ndarray) -> None:
    def signals(label, unit, arr):
        return {"label": label, "unit": unit,
                "values": [{"perc": p, stem: float(arr[p])} for p in range(101)]}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}_angles_normalized.json").write_text(json.dumps({"data": [
        signals("LeftDorsiPlanFlex", "deg", angle), signals("RightDorsiPlanFlex", "deg", angle)]}))
    (folder / f"{stem}_moments_normalized.json").write_text(json.dumps({"data": [
        signals("LeftDorsiPlanFlexMoment", "Nm/kg", moment),
        signals("RightDorsiPlanFlexMoment", "Nm/kg", moment)]}))
    events = [{"name": n, "opposite": o, "context": c, "perc": v}
              for c in ("Left", "Right")
              for n, o, v in (("Foot Off", False, 60.0), ("Foot Off", True, 12.0), ("Foot Strike", True, 50.0))]
    (folder / f"{stem}_event.json").write_text(json.dumps({"events": events}))


def test_moveshelf_reader(tmp_path):
    rows = list(csv.DictReader((EX / "curves.csv").open()))
    sel = [r for r in rows if r["trial"] == "SYN03_Walk01" and r["side"] == "L"]
    angle = np.array([float(r["ankle_angle"]) for r in sel])
    moment = np.array([float(r["ankle_moment"]) for r in sel])
    _moveshelf_trial(tmp_path / "Patient" / "Session1", "Walk01", angle, moment)
    (tmp_path / "Patient" / "Session1" / "Walk02_event.json").write_text("{}")
    cycles, skipped = read_moveshelf(tmp_path)
    assert len(cycles) == 2 and len(skipped) == 1
    rows = cli.classify_cycles(cycles, load_norms(EX / "synthetic_norms.csv"))
    assert [r["level"] for r in rows] == ["4a", "4a"]


def test_c3d_cycle_cutting_and_normalizing():
    frames = 300
    t = np.arange(frames, dtype=float)
    angles = {s: t.copy() for s in "LR"}            # value = frame number
    moments = {s: -t.copy() for s in "LR"}
    events = [("Foot Strike", "Left", 50.0), ("Foot Off", "Right", 62.0), ("Foot Strike", "Right", 100.0),
              ("Foot Off", "Left", 110.0), ("Foot Strike", "Left", 150.0), ("Foot Off", "Right", 162.0),
              ("Foot Strike", "Right", 200.0), ("Foot Off", "Left", 210.0), ("Foot Strike", "Left", 250.0)]
    cycles = cycles_from_arrays("T1", angles, moments, events, cycles="all")
    left = [c for c in cycles if c.side == "L"]
    assert len(left) == 2
    c = left[0]
    np.testing.assert_allclose(c.angle[[0, 50, 100]], [50, 100, 150])
    assert (c.foot_off, c.opp_foot_off, c.opp_foot_strike) == (60.0, 12.0, 50.0)
    angles["L"][120] = np.nan
    assert np.isnan(cycles_from_arrays("T1", angles, moments, events)[0].angle).all()


def test_c3d_file_round_trip(tmp_path):
    ezc3d = pytest.importorskip("ezc3d")
    from sc_itwp.c3d import read_c3d
    rows = list(csv.DictReader((EX / "curves.csv").open()))
    def curve(side, col):
        return np.array([float(r[col]) for r in rows if r["trial"] == "SYN02_Walk01" and r["side"] == side])
    rate, n = 100.0, 301
    # one cycle per side lasting 100 frames: L strike at frames 100 and 200, R at 150 and 250
    starts = {"L": 100, "R": 150}
    labels = ["LAnkleAngles", "RAnkleAngles", "LAnkleMoment", "RAnkleMoment"]
    pts = np.zeros((4, 4, n))
    pts[3] = 1
    for k, side in enumerate("LR"):
        f0 = starts[side]
        pts[0, k, f0:f0 + 101] = curve(side, "ankle_angle")
        pts[0, k, :f0] = curve(side, "ankle_angle")[0]
        pts[0, k, f0 + 101:] = curve(side, "ankle_angle")[-1]
        pts[0, 2 + k, f0:f0 + 101] = curve(side, "ankle_moment") * 1000   # Nmm/kg in the file
        pts[1:3, :, :] = 1.0
    c = ezc3d.c3d()
    c["parameters"]["POINT"]["RATE"]["value"] = [rate]
    c["parameters"]["POINT"]["LABELS"]["value"] = tuple(labels)
    c["data"]["points"] = pts
    c.add_parameter("POINT", "MOMENT_UNITS", ["Nmm/kg"])
    ev = [("Foot Strike", "Left", 100), ("Foot Off", "Left", 160), ("Foot Strike", "Left", 200),
          ("Foot Off", "Right", 112), ("Foot Strike", "Right", 150), ("Foot Off", "Right", 210),
          ("Foot Strike", "Right", 250), ("Foot Off", "Left", 262), ("Foot Strike", "Left", 300)]
    c.add_parameter("EVENT", "USED", [len(ev)])
    c.add_parameter("EVENT", "LABELS", [e[0] for e in ev])
    c.add_parameter("EVENT", "CONTEXTS", [e[1] for e in ev])
    c.add_parameter("EVENT", "TIMES", np.array([[0.0] * len(ev), [e[2] / rate for e in ev]]))
    path = tmp_path / "trial.c3d"
    c.write(str(path))
    cycles, notes = read_c3d(path)
    assert any("converted to Nm/kg" in s for s in notes)
    got = {cy.side: cy for cy in cycles}
    assert set(got) == {"L", "R"}
    np.testing.assert_allclose(got["L"].angle, curve("L", "ankle_angle"), atol=1e-6)
    np.testing.assert_allclose(got["L"].moment, curve("L", "ankle_moment"), atol=1e-6)
    rows_out = cli.classify_cycles(cycles, load_norms(EX / "synthetic_norms.csv"))
    assert {r["side"]: r["level"] for r in rows_out} == {"L": "2b", "R": "3"}


def test_cli_end_to_end(tmp_path):
    out, limbs = tmp_path / "trials.csv", tmp_path / "limbs.csv"
    rc = subprocess.run([sys.executable, "-m", "sc_itwp.cli", "classify-csv",
                         "--curves", str(EX / "curves.csv"), "--events", str(EX / "events.csv"),
                         "--norms", str(EX / "synthetic_norms.csv"), "--out", str(out),
                         "--limb-out", str(limbs)], capture_output=True, text=True)
    assert rc.returncode == 0, rc.stderr
    got = {(r["subject"], r["side"]): r["level"] for r in csv.DictReader(limbs.open())}
    assert got == EXPECTED
    norms_out = tmp_path / "built.csv"
    assert cli.main(["build-norms", "--curves", str(EX / "curves.csv"), "--out", str(norms_out)]) == 0
    assert load_norms(norms_out)["DorsiPlanFlex"].shape == (101, 2)


def test_sign_warning():
    cycles = read_csv(EX / "curves.csv", EX / "events.csv")
    for c in cycles:
        c.moment = -c.moment
    assert any("moment-sign" in w for w in cli._warn_conventions(cycles))


def test_packaged_shriners_norms_are_the_default():
    from importlib import resources
    ref = resources.files("sc_itwp").joinpath("data", "shriners_td_all_ages.csv")
    with resources.as_file(ref) as p:
        norm = load_norms(p)
    assert 1.1 < norm["DorsiPlanFlexMoment"][:, 0].max() < 1.3      # typical push-off peak
    assert cli._norms(None)["DorsiPlanFlex"].shape == (101, 2)
    rows = cli.classify_cycles(read_csv(EX / "curves.csv", EX / "events.csv"), cli._norms(None))
    assert {(r["subject"], r["side"]): r["level"] for r in cli.limb_rows(rows)} == EXPECTED
