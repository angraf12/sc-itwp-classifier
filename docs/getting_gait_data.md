# Getting gait data into the classifier

## What the classifier needs

For each limb and gait cycle:

| Input | Definition |
|---|---|
| Ankle angle | Sagittal ankle angle, degrees, **dorsiflexion positive**, 101 points from foot strike (0%) to the next foot strike of the same foot (100%) |
| Ankle moment | Internal sagittal ankle moment normalized to body mass, **Nm/kg, plantarflexor positive**, same 101 points |
| Foot off | Foot-off of the same foot, % of the cycle |
| Opposite foot off | Foot-off of the other foot, % of the cycle (start of single-limb support) |
| Opposite foot strike | Foot strike of the other foot, % of the cycle (end of single-limb support) |
| Norms | Typically developing mean and SD of both curves at each of the 101 points (see [norms.md](norms.md)) |

The ankle moment is required. Limbs without usable force plate data cannot be
classified, because the first rocker and the double bump are kinetic tests.

## Collecting the data

The protocol the classification was built on:

- Children walk **barefoot** at a self-selected speed in their habitual
  pattern. Do not ask them to "correct" to a heel-toe pattern.
- Collect enough walks for at least **three trials per side** with a clean
  force plate strike for that foot. An **odd number** of trials (3 or 5) is
  best: the limb's level is the most frequent trial level, ties go to the more
  severe level, and even numbers of trials produce more ties.
- Process with a conventional single-segment foot and ankle model (for example
  Plug-in Gait, the Conventional Gait Model or the Shriners Children's Gait
  Model). Trials processed with a multi-segment foot model are not suitable.

## Route A: C3D files (Vicon Nexus or any software that writes C3D)

1. Process each trial so that the C3D file contains the modelled ankle angles
   and ankle moments for both sides, and foot strike and foot off events for
   both sides (from force plates, automatic gait event detection or manual
   marking; in the SC-ITWp study, events were marked manually). You need, for each side, two foot strikes of that foot with the
   foot off and the opposite foot's foot off and foot strike between them.
2. Run:

   ```bash
   pip install "sc-itwp-classifier[c3d] @ git+https://github.com/angraf12/sc-itwp-classifier"
   sc-itwp classify-c3d data/*.c3d --out trials.csv --limb-out limbs.csv
   ```

3. Defaults match Plug-in Gait and the Shriners Children's Gait Model naming:
   `LAnkleAngles` / `RAnkleAngles` and `LAnkleMoment` / `RAnkleMoment`, first
   (X) component. If your model uses other names or components:

   ```bash
   sc-itwp classify-c3d data/*.c3d --angle-label "{side}_Ankle_Angle" --moment-label "{side}_Ankle_Moment"
   ```

   `{side}` is replaced by `L` or `R`.
4. Moments stored in Nmm/kg (common in Nexus) are converted automatically from
   the file's `POINT:MOMENT_UNITS`. Otherwise use `--moment-scale`.
5. **Check the sign conventions once with a typically developing trial.** The
   ankle angle should be positive in dorsiflexion, and the stance ankle moment
   should rise to a positive peak of roughly 1 to 1.5 Nm/kg near push-off. If
   either is inverted, use `--angle-sign -1` or `--moment-sign -1`. The program
   prints a note if the moments look inverted or in the wrong units.

By default the first complete cycle of each side in each file is classified
(one level per trial and side, as in the study). Use `--cycles all` to classify
every complete cycle.

## Route B: a Moveshelf export

If your data are in Moveshelf, export the processed trials. Each trial needs
`<trial>_angles_normalized.json`, `<trial>_moments_normalized.json` and
`<trial>_event.json`, with the signals `LeftDorsiPlanFlex` / `RightDorsiPlanFlex`
(deg) and `LeftDorsiPlanFlexMoment` / `RightDorsiPlanFlexMoment` (Nm/kg). Then:

```bash
sc-itwp classify-moveshelf path/to/export --out trials.csv --limb-out limbs.csv
```

Folders are searched recursively; the folder that holds a trial is reported as
its session. Trials with missing files or signals are listed as skipped.

## Route C: CSV from any software

Export time-normalized curves and events from Visual3D, Qualisys, Cortex,
OpenSim or your own code into two CSV files.

`curves.csv`, one row per point (101 rows per trial and side):

```
subject,session,trial,side,percent,ankle_angle,ankle_moment
P001,S1,Walk01,L,0,-3.1,-0.08
P001,S1,Walk01,L,1,-3.6,-0.11
...
```

`events.csv`, one row per trial and side:

```
subject,session,trial,side,foot_off,opp_foot_off,opp_foot_strike
P001,S1,Walk01,L,61.5,11.8,50.2
```

`subject` and `session` are optional but are used to group trials into limbs.
`side` is `L`/`R` or `Left`/`Right`. Add a `cycle` column if a trial has more
than one cycle per side. Then:

```bash
sc-itwp classify-csv --curves curves.csv --events events.csv --out trials.csv --limb-out limbs.csv
```

Time-normalizing a curve yourself, if your software does not:

```python
import numpy as np
# signal: one value per frame; fs1, fs2: frame indices of consecutive foot strikes
curve = np.interp(np.linspace(fs1, fs2, 101), np.arange(len(signal)), signal)
pct = lambda frame: 100 * (frame - fs1) / (fs2 - fs1)   # events as % of the cycle
```

## Output

`trials.csv` has one row per limb cycle: the level, each intermediate test
(first rocker, abnormalities A to D, plantarflexion bias, double bump), the
events used, and a status (`ok` or the reason it was skipped). `limbs.csv` has
one row per subject, session and side: the modal level across trials (ties to
the more severe level), whether there was a tie, and the trial levels.

## Using it from Python

```python
from sc_itwp import classify_detail, load_norms
norms = load_norms("my_norms.csv")
result = classify_detail(angle, moment, norms, foot_off=61, sls=(12, 50))
print(result["level"], result)
```
