# Four-Pi functional testbed and experimental ML — 5 December 2026

Nimesha authorised completion of network/controller, traffic/collection and an experimental RTT predictor on the available Windows 11 laptop and four Pi 4 boards. Lasindu can review, reproduce and extend the collected dataset/model on his own laptop. This is a working Wi-Fi/Ethernet testbed, not a 5G radio implementation or a completed final research study.

## Hardware and network

All four boards are powered simultaneously. C1 is a Pi 4 replacing the originally planned Pi 5. Each board needs USB-C power and its boot microSD; the tested Ethernet link does not supply power.

| Device | Role | Verified address |
|---|---|---|
| nextgen-pi1 | Pi 4 G1 generator | wlan0 10.77.10.110/24 |
| nextgen-pi2 | Pi 4 G2 generator | wlan0 10.77.10.124/24 |
| nextgen-pi3 | Pi 4 G3 generator | wlan0 10.77.10.142/24 |
| nextgen-pi4 | Pi 4 C1 hotspot/router/controller | wlan0 10.77.10.1/24; eth0 10.77.20.1/24 |
| Windows 11 laptop | Ethernet receiver; training; dashboard | Ethernet 10.77.20.2/24 |

SSID NextGen-Lab is the lab hotspot. Generator addresses are observed DHCP leases and may change. C1 forwards between the wireless and wired subnets; Windows has the return route to 10.77.10.0/24 via 10.77.20.1. Laptop ordinary Wi-Fi Internet access is separate. No NAT/Internet is provided by the lab hotspot. WPA2 protects the lab Wi-Fi; application messages do not add authentication/encryption.

The [labelled SVG](topology-four-pi.svg) and [hardware checklist](HARDWARE-CHECKLIST-20261205.md) record the verified topology. Existing network profiles/reconnect timers remain configured. The persistent setup keeps the hotspot/router available; traffic generation and shaping are deliberately launched as bounded experiment sessions.

## Power and simultaneous acceptance

Pi2 initially reported active undervoltage/throttling and disconnected. That diagnosis and earlier failed checks remain in results/health. After the user's connection/power changes, it rebooted and returned 0x0. Pi1 and C1 also returned 0x0; Pi3 retained historical-only 0x50000. The simultaneous acceptance ROUTED_FIXED_20261205T090336Z passed traffic accounting, controller/classification/cleanup and sampled health checks. Historical flags were not hidden or treated as current failures.

The experiment launcher now rejects active warning flags, missing samples, detected reboots and changed historical flags. Every run logs all four boards' firmware health periodically. This does not prove absence of every transient, especially if historical bits were already set. Real traffic may contain timeouts or pacing shortfalls even when power samples pass; raw observations remain authoritative.

## Data and model

Study directory: results/study/experimental-rtt-20261205-v2. Twelve accepted 25-second runs use light, mixed and burst profiles. All three services run on every generator. The selected one-second windows number 347 training, 171 validation and 181 test (699 total), with complete runs kept in one split. No fixture data trained the model. The plan contains an explicit pre-fitting amendment for an iPerf2 low-rate buffer incompatibility; the failed attempt was preserved and replaced with a new ID. An earlier stop-request permission failure is also excluded.

The target is next-window p95 of newly reported valid command ACK RTTs, using controller-local report availability. It does not include unacknowledged requests as zero RTT, infer one-way delay or compare clocks across hosts. Timeouts and 200 ms deadline misses are recorded separately. Configured pacing is best effort; some Pi2 runs missed nominal send counts. No constant offered-rate guarantee is inferred.

| Held-out metric | Random forest | Persistence | Training mean |
|---|---:|---:|---:|
| MAE, ms | 7.7700 | 7.4807 | 12.7946 |
| RMSE, ms | 10.3866 | 11.5399 | 13.5946 |

The model did not beat persistence on MAE. It is retained for experimental implementation/testing, not promoted as a better control policy. Depth 6 was chosen over depth 3 on validation MAE; the test split did not select hyperparameters. Training used 32 trees, minimum leaf size 5, seed 20261205 and log1p/expm1 targets. Exact package versions, feature order/units, training code/input hashes and model hash are saved with the artifact. Exported Python-standard-library inference matched scikit-learn predictions.

Key handover files: model/features.csv (features, labels, splits, predictions); model/model.json (portable artifact); model/evaluation.json (baselines, per-run scores, hashes); plan.json (whole-run assignment, profile hashes and amendment); collect-status.json (accepted/excluded attempts). Raw sender/receiver data remains under results/raw/<run_id>, and controller/report/queue/health data under results/controller/<run_id>. Run configs and source ZIP snapshots are preserved.

See [the full protocol and commands](../traffic/experimental-ml.md) for reproduction. Laptop training uses requirements-ml.txt; Pi inference has no scientific Python dependency. SSH keys and passwords are intentionally absent from the repository/evidence package. The launcher prompts for sudo and keeps the value in process memory.

## Live deployment and dashboard checks

Nine 25-second functional comparisons (three profiles by fixed/reactive/ML) passed traffic, controller and sampled-health validations. The frozen model hash was e9645ef6b2c4d2db7f7ec4e2cbb10a8b3e905678ed6a1304e96145a2638679c4. Saved live forecasts matched offline replay within 1e-7 ms. Light ML produced 65 valid device predictions and 14 ticks with all three inputs ready; mixed ML produced 68 and 18 respectively. Burst ML produced only two individual predictions, zero all-device-ready ticks, and stayed in fixed fallback. Prediction ticks also include warm-up/tail; see study-summary.json for denominators. The cause of the reporting delay was not established, and the current ML path cannot be claimed to operate effectively through burst congestion.

No ML comparison crossed the provisional 150 ms threshold. A separate real engineering run, ENGINEERING_ML_ACTUATION_20261205, used a deliberately low 1 ms threshold solely to exercise actuation. All 600 commands met the 200 ms deadline; all 600 sensor messages arrived; bulk byte accounting, controller cleanup and sampled health passed. It produced 56 valid predictions, maximum replay difference 7.11e-15 ms and p95 measured inference time 206.537 microseconds. Priority floors 5/2/2/1 were applied and final unavailable-input fallback restored fixed floors 2/2/5/1. This engineering run is excluded from model training and the policy-comparison table. Dashboard polling was enabled for this demonstration only.

The dashboard at http://127.0.0.1:8765 was visually checked with real live traffic and allocation changes. It is read-only, laptop-local, and labels completed/stale observations. The dashboard service remains available on this laptop; no traffic or shaper is left running. Start it again with scripts/start-dashboard.ps1 if the laptop restarts. Start a uniquely named routed run to see fresh traffic, supplying the frozen model explicitly for ML mode. Keep normal research collection free of dashboard polling unless documented in that protocol.

Final health at 09:32:59 UTC (15:02:59 Asia/Colombo) showed C1/Pi1/Pi2 at 0x0 and Pi3 at historical-only 0x50000. This is an observed check, not a guarantee about future power.

Study outputs include run-metrics.csv, study-summary.json, engineering-actuation.json, held-out-predictions.png/svg and policy-comparison.png/svg. The graphs show observations from one run per comparison condition; they do not establish statistical superiority. In particular, the burst ML comparison used fixed fallback, so its lower measured deadline-miss fraction cannot be attributed to ML action.

## What Lasindu should review

Reproduce the split/feature construction and baselines before changing models. Decide with the team whether to retain this one-second regression target or return to the original workbook's three-second congestion-classification plan. Confirm the deadline, scenario definitions and statistical protocol before the formal repeated benchmark. Do not mix windows from the same run between training/test, treat ACK-only predictions as loss measurements, sum connection means as synchronised network capacity, or claim that a short same-site pilot generalises to industry networks.

The original 36-run final benchmark, independent-site validation and final schema/team sign-off remain separate research work.
