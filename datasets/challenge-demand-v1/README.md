# Challenge video demand dataset

`dataset.csv` contains the 941 examples used for the Challenge random forest experiment. The examples come from six accepted hardware runs with generated video. The training split has 327 examples, validation has 323, and test has 291. Each split contains two complete runs. Use the existing `split` column so examples from the same run stay together.

| Column | Meaning |
|---|---|
| `run_id` | Experiment run identifier |
| `stream_id` | Video source number |
| `source_elapsed_s` | Sender-relative elapsed seconds at the feature cutoff |
| `split` | Train, validation, or test assignment |
| `rate_lag2`, `rate_lag1`, `rate_now` | Three consecutive nominal video demand measurements in Mbit/s, oldest first |
| `target_mbps` | Observed nominal demand in Mbit/s in the following window, approximately one second ahead |

Nominal demand is the sender's offered application load before quality reduction or intentional frame skips. Use the three rate columns as features and `target_mbps` as the target. Use `rate_now` as the persistence baseline.

`split-plan.json` lists the original run assignments, traffic patterns, and seeds. `training-metadata.json` gives the selected model settings and original evaluation. The original run used Fixed allocation and a steady cap during data collection. The test set held out the step and surprise workloads. The dataset predates the later field clips.
