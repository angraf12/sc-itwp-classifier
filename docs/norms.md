# Normative (typically developing) data

Abnormality tests A, B and D compare a limb's ankle angle and moment with the
typical range, the mean ± 2 SD of typically developing (TD) children at each
point of the gait cycle. Which norms you use therefore affects levels 1 vs 2a
and 2b vs 3. The first rocker, plantarflexion bias and double bump tests do not
use norms.

## The packaged Shriners Children's norms

This repository includes the TD reference curves used to develop the rule set
and to classify the SC-ITWp study cohort: `src/sc_itwp/data/shriners_td_all_ages.csv`,
used automatically when `--norms` is not given.

**Description.** The Shriners Children's typically developing control dataset,
collected at Shriners Children's Salt Lake City (12 Vicon Vantage cameras at
100 Hz, four AMTI Optima force plates at 1200 Hz), Greenville (12 Vantage
cameras at 120 Hz, two Optima plates at 1200 Hz) and Spokane (12 Vantage
cameras at 100 Hz, four Optima plates at 1000 Hz) between 2014 and 2022, with
the Shriners Children's Gait Model marker set and biomechanical model (Kruger
et al., *Gait & Posture* 2024;110:84-109). 89 children aged 4 to 21 years (35
boys, 54 girls) walked barefoot; three to five representative trials per limb
were averaged into one curve per limb, and the mean and SD were taken across
all 178 left and right limbs. The file holds only the sagittal ankle angle and
moment curves the classifier uses.

The dataset is also used in three age brackets for clinical reports (4-7 years,
n = 19; 8-12 years, n = 36; 13-21 years, n = 34), but the rule set was developed
and the SC-ITWp study cohort classified with all ages pooled, as packaged here.
The original classification paper compared each child with age-matched typical
data.

## Recommendation: use your own lab's norms

Gait curves depend on the lab, the marker set and model, and the protocol, so
the best reference is TD data collected in **your** lab with the **same model
and protocol** as your patients:

- barefoot walking at self-selected speed, processed with the same model;
- children spanning the ages you test, ideally several dozen;
- one averaged curve per limb, so that every limb counts once.

The thresholds of the rule set were set with the Shriners Children's norms. With
other norms, results near the 1 vs 2a and 2b vs 3 boundaries may shift. If you
can, classify a subset of limbs with both sets of norms, compare, and report
which norms you used.

For age-matched comparison, build one norm file per age band and run each age
group with its own `--norms` file.

## Building a norm file from your TD data

Put your TD curves in the same `curves.csv` format used for classification (see
[getting_gait_data.md](getting_gait_data.md)); no events file is needed. Then:

```bash
sc-itwp build-norms --curves td_curves.csv --out my_norms.csv
```

By default each limb's cycles are averaged first (grouped by `subject` and
`side`), then the mean and sample SD are taken across limbs. Use
`--per cycle` to treat every cycle as one observation. To get TD curves out of
C3D files, run your TD trials through `classify-c3d` with any norm file and use
the curves, or export them from your processing software.

Use your file with `--norms my_norms.csv`.

## File formats

CSV (recommended), 101 rows:

```
percent,angle_mean,angle_sd,moment_mean,moment_sd
0,-2.6,4.1,-0.02,0.08
1,-3.4,4.0,-0.07,0.09
...
100,-2.4,4.2,0.00,0.02
```

Angles in degrees (dorsiflexion positive), moments in Nm/kg (internal,
plantarflexor positive), SD greater than zero everywhere.

GCD (Vicon Polygon norm files) is also read directly: the `!DorsiPlanFlex` and
`!DorsiPlanFlexMoment` blocks, each followed by 101 rows of `mean sd`. To
convert: `sc-itwp convert-norms TD_Ave.GCD my_norms.csv`.

The files in `examples/synthetic/` are invented and must not be used as norms
for real data.
