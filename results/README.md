# Experiment evidence

`fixtures/` contains explicitly labelled artificial examples used by the automated tests. They are not real measurements.

Generated `raw/<run_id>/` and `controller/<run_id>/` directories remain local and are excluded from Git. Windows network backups, run diagnostics and generated archives are excluded as well. The experiment launcher recreates these folders for each new run.

The [versioned preparation and evidence bundle](https://drive.google.com/file/d/1gMz3xtQh-m-yAg_R_7uUuxEbS7rX4pid/view) preserves real individual acceptance runs, configs, controller telemetry, summaries, tests and failed attempts. The [preparation handover](../network/GENERATOR-PREPARATION.md) identifies the exact accepted run IDs and their limits.

For each new experiment retain complete sender and receiver records, actual configuration, host mapping, controller decisions/telemetry, execution status, validation and checksums. Do not substitute zero for missing RTT, discard failed attempts silently, mix fixtures with measurements, or treat separate runs as simultaneous measurements.
