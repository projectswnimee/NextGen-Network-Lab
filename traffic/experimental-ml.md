# Experimental RTT predictor and collection protocol

This is the explicitly requested experimental one-second RTT predictor. It is an addition to the provisional service contract, not final team sign-off. The older planning workbook proposed a three-second classification horizon and a 50 ms pilot deadline. This implementation instead uses a one-second regression horizon, a 200 ms application deadline, 1000 ms timeout, and a provisional 150 ms control threshold. It does not complete that older research protocol.

All four boards are Raspberry Pi 4s. Three send command, sensor and TCP bulk traffic through the fourth board's hotspot/router to the Windows Ethernet receiver. The parent Ethernet HTB cap is 10 Mbit/s. Fixed class floors are command/sensor/bulk/management = 2/2/5/1 Mbit/s; priority mode uses 5/2/2/1. Classes may borrow unused capacity up to the shared cap. Management has highest scheduler priority.

## Data contract addition

RTT reports now add `new_acks`, a list of `{seq, rtt_ms}` objects containing first valid ACKs observed since the previous report. Successful report transmission clears this batch. This is an additive schema-v1 field; older reports without the field remain acceptable for the reactive controller, but cannot train this predictor. Reports carry existing cumulative timeout/pending counters. Duplicate and post-timeout ACKs remain diagnostics, not extra RTT samples.

Command RTT is computed using sender-local monotonic timestamps. Each report's controller receipt time determines its availability. The target is the nearest-rank p95 of **new ACK RTT observations reported to the controller during the next one-second window**. It is not one-way delay, not a timestamp comparison between hosts, and not the RTT of every request sent in that future window. Reporting latency is part of this observation definition. A window without valid ACK observations has a missing label, never zero. Timeout/deadline-miss rates are evaluated separately.

Features use only information available by the decision cutoff: recent ACK p95/mean, latest rolling p95, report/ACK ages, pending commands, recent sent/timeout rates, and the latest available per-class Ethernet rates. The telemetry timestamp is captured after the kernel queries complete. Report gaps, stale telemetry, missing ACK observations and incomplete future windows are excluded. The feature extractor is shared by offline preparation and live inference.

## Experimental collection

The immutable study plan assigns twelve 25-second runs before fitting: six training, three validation, three test. Each split contains light, mixed and bursty profiles. Collection order is seeded and shuffled. Complete runs, including all device records, stay in one split. This is a small same-site pilot dataset; repeated windows and devices are not independent new environments.

During the first collection, iPerf2 rejected its default 131072-byte write buffer at the light profile's 0.5 Mbit/s rate. Before fitting, the plan was explicitly amended to use a 16384-byte buffer for that profile and a new replacement run ID. The original plan/status and failed raw attempt were preserved; no model score motivated this amendment. An earlier stop-request permission failure is also excluded.

Profiles use actual generated traffic: light bulk targets 0.5 Mbit/s per generator; mixed/bursty bulk targets 8 Mbit/s per generator, subject to real TCP/network limits. Mixed sensor traffic requests 1024 bytes every 10 ms. Bursty sensor traffic alternates a 100 ms base interval with a 2 ms interval for three seconds of each eight-second period. These are application payloads and best-effort schedules, not guaranteed wire rates. Raw manifests preserve actual counts and shortfalls. No artificial network delay or fake measurement is used.

Each run has a read-only health preflight and periodic SSH firmware samples from all four boards. Missing samples, active power/throttle flags, a reboot or changed historical flags reject a run. Historical flags already present at baseline are retained. Sampling cannot rule out every short transient, especially when the same historical bits were already set. The health polling itself adds recorded management traffic. Controller wall clocks may be unsynchronised; ordering/features use its monotonic clock and provenance uses the Windows run ID/UTC records.

## Training and evaluation

Laptop training uses scikit-learn RandomForestRegressor with 32 trees, minimum leaf size 5, log1p RTT targets, and a fixed seed. Depth 3 or 6 is selected on validation MAE only. No test rows select hyperparameters. Baselines are the most recent one-second p95 (persistence) and the training mean. Evaluation records MAE/RMSE overall and per held-out run. These scores do not establish causal controller improvements.

The portable model is JSON tree arrays, with feature order, source hashes, plan hash and package versions. Controller inference uses Python's standard library; no pickle or scikit-learn installation is needed on the Pis. Native and portable predictions must match numerically before deployment. Every live prediction logs its feature vector, cutoff, prediction and inference time so offline replay can verify the exact deployed model.

The experimental ML controller predicts once per second, requests priority allocation when any valid forecast exceeds the frozen 150 ms threshold, and uses the same hold time/floors/cap as the reactive baseline. Missing/stale inputs force fixed mode. Initial collection and policy comparison are separate stages; the frozen model is not refit during comparison. One run per profile/policy provides a functional check, not the original 36-run repeated final benchmark or evidence of statistical superiority.

## Reproduce on the configured Windows laptop

Use `.venv/Scripts/python.exe` from the project root. Install laptop training dependencies with `-m pip install -r requirements-ml.txt` if needed. Keep the actual private SSH key outside the repository.

1. `-m lab.study prepare --directory results/study/<unique-study> --duration 25`
2. `-m lab.study collect --directory results/study/<unique-study> --key <actual-key> --iperf <actual-Windows-iperf2.exe>`
3. `-m lab.train --plan results/study/<unique-study>/plan.json --output results/study/<unique-study>/model`
4. `-m lab.study compare --directory results/study/<unique-study> --model results/study/<unique-study>/model/model.json --key <actual-key> --iperf <actual-Windows-iperf2.exe>`
5. `-m lab.study_report --directory results/study/<unique-study> --model results/study/<unique-study>/model/model.json`

The launcher prompts once for sudo per batch and holds the password only in memory. Runs preserve raw evidence and reject overwriting an existing run ID. Failed runs need a new recorded plan/run ID; never relabel a failed measurement as successful. Each controller session is bounded and removes its owned shaper on exit; the explicit stop request uses the project folder rather than root-owned results. A 90-second allowance covers deployment/collection overhead, with an additional systemd time limit.

After collection, `-m lab.dashboard --key <actual-key>` starts a read-only dashboard on `http://127.0.0.1:8765`. It polls the controller every two seconds and labels completed/stale observations. Keep dashboard polling off during research collection unless it is explicitly included in the protocol.

Sources: [iPerf2 manual](https://iperf2.sourceforge.io/iperf-manpage.html), [RandomForestRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestRegressor.html), [data leakage guidance](https://scikit-learn.org/stable/common_pitfalls.html), [Raspberry Pi firmware health flags](https://github.com/raspberrypi/utils/blob/master/vcgencmd/vcgencmd.1).
