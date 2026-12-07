"""Rule-based SC-ITWp classifier (rule set v2.40).

Assigns one of the six Shriners Children's Persistent Idiopathic Toe Walking
(SC-ITWp) levels (1, 2a, 2b, 3, 4a, 4b) to one gait cycle of one limb, from the
sagittal ankle angle and the internal sagittal ankle moment.

The levels and their priority order follow Childers et al., Gait & Posture
2026;130:110281 (Table 1). That paper assigns levels by expert visual judgment;
this module replaces the judgment with fixed numerical tests whose thresholds
were set with a clinician author of the classification. See docs/rules.md.

Input conventions (see docs/getting_gait_data.md):
    angle   101 points, 0-100% of the gait cycle from ipsilateral foot strike,
            degrees, dorsiflexion positive.
    moment  101 points, internal ankle moment, Nm/kg, plantarflexor positive.
    norm    {"DorsiPlanFlex": (101, 2) array of [mean, sd],
             "DorsiPlanFlexMoment": (101, 2) array of [mean, sd]}.
    fo      ipsilateral foot-off, % of the gait cycle (integer index).
    sls     (opposite foot-off, opposite foot-strike) as % of the gait cycle,
            bracketing single-limb support, or None.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

RULE_SET_VERSION = "2.40"
LEVELS = ("1", "2a", "2b", "3", "4a", "4b")
LEVEL_RANK = {level: rank for rank, level in enumerate(LEVELS, start=1)}


@dataclass(frozen=True)
class Cfg:
    """Thresholds and windows. The defaults are rule set v2.40.

    Changing any value gives a different classifier; report it if you do.
    """

    ic_sanity: float = -13.0         # first rocker needs initial-contact angle >= this (deg)
    loading_floor: float = -0.04     # first rocker needs min moment over 0-10% below this (Nm/kg)
    band_sd: float = 2.0             # typical range = norm mean +/- band_sd * SD
    frac: float = 0.20               # abnormal if more than this share of window points is out of range
    two_sided: bool = False          # Sub-A/B/D count only the plantarflexion side of the range
    slope_thr: float = -0.1          # Sub-C: ankle-angle slope (deg per % cycle) below this
    subc_window: str = "sls"         # Sub-C window: "sls" (single-limb support) or "10_50"
    subb_truncate_at_peak: bool = True   # Sub-B window ends at the stance moment peak
    subd_gate: float = -15.0         # Sub-D also needs mean swing angle below this (deg)
    subd_in_both_branches: bool = True   # Sub-D counts as an abnormality with or without a first rocker
    subd_use_count: bool = True      # Sub-D uses the out-of-range count plus the gate (else gate only)
    pf_mean_stance: float = -10.0    # plantarflexion bias: mean stance angle below this (deg)
    pf_peak_df_window: str = "none"  # optional peak-dorsiflexion limit for PF bias: full | sls | none
    pf_peak_df_thr: float = 5.0      # used only if pf_peak_df_window is not "none"
    dbl_end: str = "fo"              # double-bump search ends at foot-off ("fo") or 50% ("fixed50")
    dbl_diff_windows: bool = True    # the two peaks must come from different windows
    lr_end: int = 25                 # early window is before this % of the cycle
    dbl_single_early_is_4b: bool = True   # PF-biased limb with only an early peak -> 4b
    peak_min: float = 0.1            # a moment peak counts only above this (Nm/kg)


def _peaks(sig: np.ndarray, lo: int, hi: int) -> list[int]:
    return [i for i in range(max(lo, 1), min(hi, len(sig) - 1))
            if sig[i] > sig[i - 1] and sig[i] > sig[i + 1]]


def _frac_out(x, mean, sd, k, two_sided, sign) -> float:
    z = (x - mean) / sd
    out = (np.abs(z) > k) if two_sided else ((z * sign) > k)
    return out.mean() if len(out) else 0.0


def classify(angle, moment, norm, fo, sls, cfg: Cfg = Cfg()) -> str:
    """Return the SC-ITWp level ("1", "2a", "2b", "3", "4a" or "4b")."""
    return classify_detail(angle, moment, norm, fo, sls, cfg)["level"]


def classify_detail(angle, moment, norm, fo, sls, cfg: Cfg = Cfg()) -> dict:
    """Return the level and the intermediate tests.

    Keys: level, first_rocker, sub_a, sub_b, sub_c, sub_d, abnormal, pf_bias,
    double_bump (pf_bias and double_bump are None when a first rocker is present).
    """
    a = np.asarray(angle, dtype=float)
    m = np.asarray(moment, dtype=float)
    ka, sa = norm["DorsiPlanFlex"][:, 0], norm["DorsiPlanFlex"][:, 1]
    km, sm = norm["DorsiPlanFlexMoment"][:, 0], norm["DorsiPlanFlexMoment"][:, 1]
    fo = int(max(20, min(fo, 99)))
    st = fo + 1  # stance = points 0..fo inclusive; swing = fo..100

    # 1. First rocker: heel-first contact and a dorsiflexor moment in loading response.
    present = (a[0] >= cfg.ic_sanity) and (m[:11].min() < cfg.loading_floor)

    # 2. Abnormality sub-tests.
    sub_a = _frac_out(a[:st], ka[:st], sa[:st], cfg.band_sd, cfg.two_sided, -1) > cfg.frac
    hi = st
    if cfg.subb_truncate_at_peak:
        pk = 11 + int(np.argmax(m[11:st])) if st > 12 else 11
        hi = pk + 1
    sub_b = (_frac_out(m[11:hi], km[11:hi], sm[11:hi], cfg.band_sd, cfg.two_sided, +1) > cfg.frac
             if hi > 11 else False)
    if cfg.subc_window == "sls":
        seg = a[sls[0]:sls[1] + 1] if (sls and sls[1] - sls[0] >= 3) else np.array([])
    elif cfg.subc_window == "10_50":
        seg = a[10:51]
    else:
        raise ValueError(f"Unsupported Sub-C window: {cfg.subc_window}")
    sub_c = len(seg) >= 3 and np.polyfit(np.arange(len(seg)), seg, 1)[0] < cfg.slope_thr
    sw = a[fo:]
    mean_sw = sw.mean()
    if cfg.subd_use_count:
        sub_d = ((_frac_out(sw, ka[fo:], sa[fo:], cfg.band_sd, cfg.two_sided, -1) > cfg.frac)
                 and mean_sw < cfg.subd_gate)
    else:
        sub_d = mean_sw < cfg.subd_gate
    abnormal = bool(sub_a or sub_b or sub_c or (cfg.subd_in_both_branches and sub_d))
    flags = dict(first_rocker=bool(present), sub_a=bool(sub_a), sub_b=bool(sub_b),
                 sub_c=bool(sub_c), sub_d=bool(sub_d), abnormal=abnormal,
                 pf_bias=None, double_bump=None)
    if present:
        return {**flags, "level": "2a" if abnormal else "1"}

    # 3. Plantarflexion bias (no first rocker).
    mean_st = a[:st].mean()
    if cfg.pf_peak_df_window == "full":
        pdf = a[:st].max()
    elif cfg.pf_peak_df_window == "sls":
        pdf = a[sls[0]:sls[1] + 1].max() if (sls and 0 <= sls[0] <= sls[1] < len(a)) else np.inf
    else:
        pdf = -1e9
    pf = (mean_st < cfg.pf_mean_stance) and (mean_sw < 0) and (pdf <= cfg.pf_peak_df_thr)

    # 4. Double bump: moment peaks before and after lr_end % of the cycle.
    end = fo + 1 if cfg.dbl_end == "fo" else 51
    pk = _peaks(m, 0, end)
    early = late = 0.0
    dbl = False
    if cfg.dbl_diff_windows:
        lr = [p for p in pk if p < cfg.lr_end]
        ts = [p for p in pk if p >= cfg.lr_end]
        if lr and ts:
            early = max(m[p] for p in lr)
            late = max(m[p] for p in ts)
            dbl = early > cfg.peak_min and late > cfg.peak_min
    else:
        top = sorted(pk, key=lambda i: m[i], reverse=True)[:2]
        if len(top) == 2:
            top.sort()
            early, late = m[top[0]], m[top[1]]
            dbl = early > cfg.peak_min and late > cfg.peak_min
    flags.update(pf_bias=bool(pf), double_bump=bool(dbl))
    if pf and dbl:
        return {**flags, "level": "4a" if late > early else "4b"}
    if pf and cfg.dbl_single_early_is_4b and pk and not dbl:
        lr = [p for p in pk if p < cfg.lr_end]
        if lr and m[max(lr, key=lambda i: m[i])] > cfg.peak_min and not [
                p for p in pk if p >= cfg.lr_end and m[p] > cfg.peak_min]:
            return {**flags, "level": "4b"}
    return {**flags, "level": "3" if abnormal else "2b"}
