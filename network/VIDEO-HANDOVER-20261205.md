# Three-video handover — 5 December 2026

## Ready to demonstrate

The four-Pi hardware prototype is operating on Nimesha's Windows 11 laptop. All four boards are Pi 4 Model B: nextgen-pi1/2/3 generate traffic; nextgen-pi4 is the hotspot/router/controller. The laptop receives over Ethernet. Keep all USB-C supplies connected; this Ethernet connection supplies no power.

1. Power all boards and connect the controller Ethernet to the configured laptop.
2. The saved NextGen-Lab hotspot and client profiles reconnect automatically; retain wired controller access. Check current DHCP addresses if a node does not appear.
3. Open a PowerShell terminal in the project directory and run `./scripts/start-dashboard.ps1 -EnableRuns`. Enter sudo in the terminal only. Leave that terminal running.
4. Open http://127.0.0.1:8765. Verify all four SSH indicators are green and no current power faults are reported.
5. Choose ML · video-demand forecast, 20 or 30 seconds, then Start three videos. Preparation/collection takes additional time. Only one experiment can run at a time.
6. Watch the source and received frame pairs, offered/received curves, next-second forecasts and actual controller floors. Final reconciled loss appears after collection. Idle results are labelled historical.
7. For the earlier command/sensor/bulk experiment use the page's link to /traffic.

## Network and files

Generators last observed: Pi1 10.77.10.110, Pi2 10.77.10.124, Pi3 10.77.10.142, all /24 via hotspot10.77.10.1. Controller Ethernet10.77.20.1/24 to laptop10.77.20.2/24; laptop return route10.77.10.0/24 via10.77.20.1. This is an isolated routed lab; it does not provide Internet. The configured shared shaping cap is10Mbit/s, not measured physical Wi-Fi capacity.

Laptop assets: media/video-v2 (all streams). Each generator: ~/nextgen-lab-v1/video-assets/v2 (its own stream). The manifest hashes original bytes; every frame and reference MP4 is verified before replay. Three eight-second 480x270 generated campus scenes loop; real JPEG frames are paced as smooth varying traffic. MP4 is a reference download, not the transmitted encoding. No camera or personal footage is used.

Video UDP ports5005/5006/5010 map to three classes. Fixed video floors3/3/3 plus management1; classes can borrow unused capacity. Ordinary adaptive/ML changes are limited to0.25Mbit/s per class per update. Fresh reports/requests are required; controller stale-update fallback resets to3/3/3. Shaping is removed after a run, with hotspot/router left operational.

## Verified evidence

Ten video runs completed: one initial20-second adaptive acceptance; six30-second fixed collection runs; one30-second ML UI run; two20-second ML UI acceptance runs. Collection split: VIDEO_TRAIN_1/2_20261205, VIDEO_VALIDATION_1/2_20261205, VIDEO_TEST_1/2_20261205. Use the complete run IDs in the saved plan. There are303 training,297 validation,303 test examples. Whole runs are separated; future wave phase is not a feature.

Final acceptance: DASH_ML_20261205T105051Z_cc5199.

| Source | Sent frames | Complete frames | Missing datagrams | Sent datagrams | Frame ACK p95 ms |
|---|---:|---:|---:|---:|---:|
| Pi1 |294|294|0|4704|159.85|
| Pi2 |236|236|0|4552|192.23|
| Pi3 |229|229|0|4719|212.31|

All complete JPEGs matched their reference hashes; no corrupt frames were accepted. No complete-frame arrival gap exceeded500ms. No data packets or frames were missing in this final run. The prior acceptance DASH_ML_20261205T104702Z_2de0c3 did lose four Pi3 datagrams and two frames; earlier loss is retained, not overwritten. ACK RTT includes the whole frame transfer/assembly/return ACK; it is not one-way or browser playback latency. Source sampling skips/repeats reference indexes intentionally; sent frame sequences distinguish that from network loss.

All ten runs passed recorded health and controller cleanup validation. Pi3 retained previously recorded historical undervoltage flags, but no current power flags were observed in accepted runs. The earlier failed power attempts remain in the older archive. The controller wall clock is wrong; do not compare wall-clock timestamps across devices. Rate/RTT calculations use differences on one monotonic clock.

Final run logged23 allocation samples. Video floors summed to9, management1, and ordinary smoothing checks passed. Maximum observed offered sum was7.351Mbit/s (estimated datagram wire overhead). All55 eligible live predictions replayed with zero difference from the frozen JSON model; their features matched consecutive prior source reports at the training cadence. The saved controller decisions include safe_fixed_stale_request after updates ceased, followed by successful shaper removal.

## ML result and limits

A32-tree random forest, with depth selected only on validation runs, predicts emitted source traffic approximately one second ahead from three past measured rates. The held-out test MAE was0.051450Mbit/s; persistence0.100291, trend0.087831, training mean0.188724. The separate older RTT model did not beat persistence; these findings must not be merged.

This is a small same-site, smoothly generated workload pilot. It does not establish superior allocation, congestion handling, video QoE or generalisation to normal H264 cameras. Complete-frame integrity is separate from loss and playback. A below-capacity demonstration cannot prove ML is needed. Lasindu's next research step is a predeclared multi-run policy comparison with more workload/environment variation and independent evaluation.

## Saved deliverables

Source/protocol/tests are in Git. Raw measurements and assets are outside Git: results/video/<run_id>, results/controller/<run_id>, results/video-study-20261205/plan.json and collection.json, results/video-model/model.json/evaluation.json/predictions.jsonl. The video release ZIP contains these, assets, preview pairs, dependency versions and per-file SHA256 hashes. It contains no keys, Wi-Fi credentials or sudo password. Keep the original bytes when rechecking hashes; source evolved during this development sequence, and the last two acceptances include live feature-vector replay and stale-request decisions. The final acceptance additionally verifies matching training/live report cadence.

29 automated software checks passed. The final browser display showed all four SSH connections, real source/received images, completed counts, historical labels and bandwidth/forecast values. Restarting the dashboard clears in-memory view history, while saved raw files remain available. Only start scripts after checking the actual machine's OS and paths.
