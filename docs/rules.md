# The SC-ITWp rule set (v2.40)

The Shriners Children's Persistent Idiopathic Toe Walking classification
(SC-ITWp; Childers et al., *Gait & Posture* 2026;130:110281) sorts each limb into
one of six levels from sagittal-plane ankle kinematics and kinetics. In the
original paper, trained raters assign the level by eye from one representative
trial, compared with typical data. This software replaces that judgment with
fixed numerical tests. The thresholds were set with Dr. Jon R. Davids, an author
of the classification, over four rounds of expert review (see the README).

All curves are 101 points (0 to 100% of the gait cycle, from foot strike).
"Typical range" means the normative mean ± 2 SD at each point.

## The six levels

| Level | First rocker | Plantarflexion bias + double bump | Abnormality |
|---|---|---|---|
| 1 | present | n/a | none |
| 2a | present | n/a | one or more |
| 2b | absent | no | none |
| 3 | absent | no | one or more |
| 4a | absent | yes, later moment peak larger | n/a |
| 4b | absent | yes, earlier peak larger or equal, or a single early peak | n/a |

Priority order (as in Childers et al.): first rocker, then other abnormality,
then plantarflexion bias in stance and swing, then the moment double bump.

## Tests

| Test | Signal and window | Rule |
|---|---|---|
| First rocker | angle at 0%; moment at 0 to 10% | present if initial-contact angle ≥ -13° **and** minimum moment < -0.04 Nm/kg (a dorsiflexor moment) |
| Abnormality A | angle, stance (0% to foot-off) | more than 20% of points below the typical range |
| Abnormality B | moment, 11% to the stance moment peak | more than 20% of points above the typical range |
| Abnormality C | angle, single-limb support (opposite foot-off to opposite foot-strike) | linear slope < -0.1° per 1% of the cycle (inverted second rocker) |
| Abnormality D | angle, swing (foot-off to 100%) | more than 20% of points below the typical range **and** mean swing angle < -15° |
| Plantarflexion bias | angle | mean stance angle < -10° **and** mean swing angle < 0° |
| Double bump | moment, 0% to foot-off | a local peak > 0.1 Nm/kg before 25% of the cycle **and** one at or after 25% |

Abnormalities A to D apply whether or not a first rocker is present.
Plantarflexion bias and the double bump are checked only when the first rocker
is absent. A plantarflexion-biased limb with a single early peak above
0.1 Nm/kg and no later one is assigned 4b.

Implementation details: foot-off is clamped to 20 to 99% of the cycle; the
foot-off point belongs to both stance and swing; event percentages are rounded
to whole percent; abnormality C is not tested (treated as absent) when
single-limb support is shorter than 3% of the cycle.

## Changing the rules

Every threshold and window above is a field of `sc_itwp.Cfg`, and the defaults
are rule set v2.40:

```python
from sc_itwp import Cfg, classify
level = classify(angle, moment, norms, foot_off, (opp_fo, opp_fs), Cfg(pf_mean_stance=-8.0))
```

A changed configuration is a different classifier. If you publish results from
one, report every changed value.

## Version history of the rules

The five changes that define v2.40, relative to the starting configuration
evaluated in the expert agreement analysis:

1. Abnormality D applies in both first-rocker branches, with the mean swing
   angle gate at -15°.
2. Initial-contact angle threshold for the first rocker tightened from -15° to
   -13°.
3. Loading-moment threshold changed from -0.02 to -0.04 Nm/kg.
4. Abnormality B window ends at the stance moment peak.
5. The two double-bump peaks must come from different windows (before and
   after 25%).
