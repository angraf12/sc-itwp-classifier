# sc-itwp-classifier

Rule-based classification of persistent idiopathic toe walking (ITWp) with the
**Shriners Children's Persistent Idiopathic Toe Walking classification
(SC-ITWp)**, from sagittal ankle kinematics and kinetics measured by 3D gait
analysis.

Given each limb's ankle angle and ankle moment over a gait cycle, the software
assigns one of six SC-ITWp levels (1, 2a, 2b, 3, 4a, 4b) per trial and combines
a limb's trials into one level. It implements rule set **v2.40**, the version
used to classify the multicenter SC-ITWp study cohort.

> Research software. It is not a medical device and is not intended to
> diagnose or to guide treatment of an individual patient on its own.

## The classification

SC-ITWp was described by Childers et al. (2026), who reported its reliability
when applied by trained raters. Levels are assigned in this priority order:

| Level | Defining features |
|---|---|
| 1 | Kinetic first rocker present; no other ankle abnormality |
| 2a | First rocker present; one or more minor kinematic or kinetic abnormalities |
| 2b | First rocker absent; no other abnormality |
| 3 | First rocker absent; one or more minor abnormalities |
| 4a | First rocker absent; plantarflexion bias in stance and swing; double-bump ankle moment, second peak larger |
| 4b | First rocker absent; plantarflexion bias; double bump, first peak larger |

Childers et al. assign levels by visual judgment of a representative trial. This
software turns each criterion into a fixed numerical test (for example, a
first rocker needs a dorsiflexor ankle moment below -0.04 Nm/kg in the first
10% of the cycle). The full rules are in [docs/rules.md](docs/rules.md).

## Install

Python 3.9 or later.

```bash
pip install "sc-itwp-classifier[c3d] @ git+https://github.com/angraf12/sc-itwp-classifier"
```

Drop `[c3d]` if you will not read C3D files. To work from a clone:

```bash
git clone https://github.com/angraf12/sc-itwp-classifier
cd sc-itwp-classifier
pip install -e ".[test]"
pytest
```

## Try it

The repository includes invented example data in which each level appears once:

```bash
sc-itwp classify-csv --curves examples/synthetic/curves.csv --events examples/synthetic/events.csv \
    --out trials.csv --limb-out limbs.csv
```

`limbs.csv` should show levels 1, 2a, 2b, 3, 4a and 4b.

## Your own data

[docs/getting_gait_data.md](docs/getting_gait_data.md) explains how to collect
the data and how to get it in, from:

- **C3D files** with modelled ankle angles, moments and gait events (for example
  from Vicon Nexus): `sc-itwp classify-c3d *.c3d`
- a **Moveshelf** export: `sc-itwp classify-moveshelf <folder>`
- **CSV** files from any other software: `sc-itwp classify-csv`

In short: barefoot walking at self-selected speed, a conventional
single-segment foot model, ankle moments from force plates, and at least three
trials per side (an odd number avoids ties).

## Normative data

Three of the tests compare a limb with the typical range (mean ± 2 SD of
typically developing children). The Shriners Children's reference curves used
to develop the rules (89 typically developing children, 178 limbs, ages 4 to
21, all ages pooled) are included and used by default. You can, and ideally
should, use reference curves from your own lab built with the same model and
protocol: `sc-itwp build-norms` makes the file. See [docs/norms.md](docs/norms.md).

## How the rules were developed and checked

- **Thresholds.** The numerical thresholds were set with a clinician author of
  the classification (Dr. Jon R. Davids) over four rounds of expert review and
  algorithm refinement.
- **Agreement with expert classification.** Twenty-three candidate
  configurations were compared on 54 limbs classified by the expert. Rule set
  v2.40 agreed exactly on 49 of 54 limbs (90.7%; quadratic-weighted kappa
  0.985), and every disagreement was between adjacent levels. These limbs were
  also used to choose the configuration, so agreement in new data may be lower.
  Independent validation is still needed.
- **This implementation.** The SC-ITWp study cohort was classified with the
  laboratory's production version of the algorithm. This open implementation
  was written from that algorithm's source code and rule specification and
  reproduces its level for 6,018 of 6,070 barefoot limb-trials (99.1%).

## Citing

If you use this software, please cite the classification and the software
(see `CITATION.cff`):

- Childers S, Brown S, Kephart D, Bagley A, Kulkarni VA, Davids JR. Reliability
  and utility of a novel classification scheme for gait deviations in children
  with persistent idiopathic toe walking. *Gait & Posture*. 2026;130:110281.
  https://doi.org/10.1016/j.gaitpost.2026.110281
- Graf A, Chafetz R, Davids JR. Quantitative assessment of gait patterns in
  children with persistent idiopathic toe walking. In preparation.

## License

MIT. See [LICENSE](LICENSE).
