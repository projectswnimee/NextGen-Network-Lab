# Network Challenge handover / 5 December 2026

## Ready now

The Windows11 dashboard, source replay, root capacity control, reactive/experimental-ML allocation, quality/fps adaptation, canvas observations, recovery scenarios, repeatable comparisons and HTML/CSV/SVG reports are implemented. Forty-four automated tests pass. The18-run paired comparison completed on Pi1/Pi2 plus the Pi4 controller. Original command/sensor/bulk and original video modes remain available.

Pi3 is isolated from traffic by default. It briefly reported current undervoltage/throttling0x50005 during CHD_REACTIVE_20261205T141315Z_c5bada. That attempt is excluded and preserved. Nimesha reported that its power cannot be changed now. A currently clear idle flag is not proof of a repair. Replace/check its supply/cable and repeat health/load acceptance before claiming a full three-generator challenge comparison. Do not merge the two-source comparison with a future three-source study.

## Demonstrate

1. Keep C1/nextgen-pi4 connected by Ethernet to the configured Windows laptop. Power Pi1 and Pi2. Pi3 can remain idle.
2. In the project directory run `./scripts/start-dashboard.ps1 -EnableRuns`. Enter the controller sudo password in the terminal only; leave the terminal running. The project virtual environment is selected automatically.
3. Open http://127.0.0.1:8765. Keep participating sources set to Pi1 + Pi2. Verify their SSH and power checks plus C1; the isolated Pi3 is not a participating data source.
4. Select a scenario, workload and policy. Reactive is the default. Start a30-second challenge. Observe actual controller floors, changing JPEG quality, source input/emitted/received counters and final reconciled delivery.
5. For canvas measurements, keep each preview visible; at least60% of its canvas must intersect the viewport. Off-screen/background time is not counted as smooth playback. Narrow layouts may observe one preview at a time.
6. Compare all policies runs18 bounded experiments with the selected topology/duration. Finish-current-run-and-stop ends a suite between runs without discarding completed data. CLI resume uses the same ID, topology, duration and frozen model; failed attempts retain their original IDs and evidence.
7. Saved reports and comparison links survive dashboard restart. Download CSV/JSON or the standalone SVG chart from the comparison page. `/video` opens the older video mode; `/traffic` opens the original mixed-service mode.

The tested addresses are G1 10.77.10.110, G2 10.77.10.124, G3 10.77.10.142, C1 Ethernet10.77.20.1 and hotspot10.77.10.1, Windows receiver10.77.20.2. DHCP leases must still be checked if a board's address changes. Other laptops need their actual OS/config confirmed. Forecast/allocation computation runs on the laptop; C1 enforces tc budgets. The lab remains routed Wi-Fi-to-Ethernet, not a commercial5G network.

## Evidence and interpretation

Comparison ID: CHD_ML_20261205T143048Z_874123. Eighteen30-second runs,2 scenarios,3 paired seeds,3 policies, cyclic policy order, active_streams=[1,2]. All18 passed recorded health/cleanup and source/receiver/tc/model-input audits. The same quality/fps feedback algorithm runs in all policies. Results include real losses and freezes; poor performance alone is not excluded.

In the busy-link pilot, mean observed canvas-freeze fractions were1.940% fixed,0.873% reactive and0.543% ML; codec PSNR means were33.112,32.885,33.203dB respectively. These are small single-site engineering observations with3 runs/cell and ranges, not confidence intervals or proof of superiority. The generated workload families were already seen during model development, and two sources may underload the configured cap. Inspect the complete reports rather than selecting one favourable metric.

The broader nominal-demand model used6 accepted three-generator collection runs, split by whole run:2 train,2 validation,2 unfamiliar test. Sample counts327/323/291. Held-out MAE0.349520Mbit/s for RF, persistence0.300781, trend0.340598. The model did not beat persistence on unfamiliar traffic, so reactive remains the default and ML stays experimental. Native/portable inference parity passed; exact live-model replays are recorded in each audited ML run. This artifact is unrelated to the older emitted-video model and RTT model.

Healthy two-source recovery run: CHD_REACTIVE_20261205T142326Z_0b49d1. Pi2's application pause/resume and both sources' feedback-stale/restored events were observed. Actual controller decisions include safe_equal_stale_request. The visible Pi2 canvas recorded one freeze of approximately3.9seconds; both sources resumed higher quality after feedback restoration. This tests planned application/control outages, not physical Wi-Fi disconnection or electrical repair.

Legacy regression: CH_LEGACY_REGRESSION_20261205,10seconds, Pi1/Pi2 + C1. Traffic, controller and health validators passed. Actual Pi1 command outcomes98 on-time/2 timeouts; Pi2 97 on-time/1 late. These outcomes are retained, not rewritten as perfect delivery. The original HTB2/2/5/1Mbit/s floors and cleanup were verified.

## Files and reproducibility

- traffic/network-challenge.md: versioned protocol, units, scenario stages, timeout rules, measured-versus-requested semantics and limits.
- lab/challenge_* and lab/experiment_lease.py: assets, protocol, sender/receiver, root enforcement, driver, model, audits, reports and run/suite controls.
- media/challenge-v1: generated quality ladder; media/video-v2: original generated references. Both remain outside Git.
- results/challenge/<run_id>: per-run configs, exact deployed source ZIPs, packet/frame/report/browser logs, senders, actual controller logs, health, summaries, audits and reports.
- results/challenge-studies/CH_DATA_20261205 and results/challenge-model: original plan, split definitions, frozen model, per-example predictions and evaluation.
- results/challenge-comparisons/<suite_id>: immutable initial matrix, execution state, all per-run metrics, group means/ranges, CSV, JSON, HTML and SVG.
- Excluded attempts CH_ACCEPT_20261205 (start-signal write permissions, later fixed) and CHD_REACTIVE_20261205T141315Z_c5bada (Pi3 power) remain in the bundle. The first attempt's controller watchdog cleanup is separately preserved.

The release includes source, models, assets, raw results and SHA256 hashes. Redundant asset transport ZIPs may be omitted because the actual asset files are included; original local caches remain untouched. Per-run source ZIPs are retained because software evolved during development. No keys, Wi-Fi credentials, sudo password or personal recordings are included.

Receiver arrival gaps are not browser freezes. Whole-frame ACK RTT includes frame transfer/assembly/return acknowledgement and is not one-way latency. Canvas v2 observes draw commands with visibility checks, not physical screen presentation. Codec PSNR excludes missing frames and is not an overall QoE score. The controller wall clock differs from the laptop; rate/RTT/recovery calculations use appropriate differences on one monotonic clock. Current power checks are periodic observations and cannot prove the absence of every transient electrical event.

Remaining physical action: repair Pi3 power and run the saved comparison with all3 generators under a new study ID. Independent environments, additional real recordings and a larger predeclared research study remain necessary before broad ML or industry claims.

## Final release verification

{
  "software_tests_passed": 44,
  "accepted_challenge_runs": 27,
  "excluded_attempts": [
    "CH_ACCEPT_20261205",
    "CHD_REACTIVE_20261205T141315Z_c5bada"
  ],
  "comparison_runs": 18,
  "exact_live_model_replays": 502,
  "final_run": "CHD_ML_20261205T151045Z_a46ecc",
  "pi3_full_comparison": "blocked by intermittent undervoltage",
  "ml_heldout_mae_mbps": 0.3495201139,
  "persistence_heldout_mae_mbps": 0.3007809139
}
