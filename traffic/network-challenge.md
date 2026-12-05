# Network Challenge / experimental contract v1

This extension is separate from the original command/sensor/bulk and original three-video experiments. It operates on the verified Windows11 laptop, Debian13 Pi4 generators and Pi4 controller. The controller is nextgen-pi4, not a Pi5. Sources nextgen-pi1/2/3 use the NextGen-Lab hotspot; the receiver remains10.77.20.2 over Ethernet. Existing network addressing, credentials and firewall rules are preserved.

## Purpose and scope

Compare fixed equal allocation, reactive allocation and experimental ML allocation against controlled parent-capacity changes. All three policies use exactly the same source quality/frame adaptation and equal video-class priorities. This avoids comparing a full adaptive pipeline with an unfairly disabled sender baseline. The configured cap is an experiment input, not an estimate of physical Wi-Fi capacity. Application inputs are generated scenes replayed from disk, not live cameras or ordinary H264/RTP video.

The current deployment can explicitly select all3 generators or a degraded Pi1/Pi2 mode. In degraded mode Pi3 receives no deployment or traffic-generation command and is absent from run health validation; it can remain associated with the hotspot and may receive the dashboard's lightweight read-only SSH health checks. All evidence declares active_streams. Two-source results cannot certify the full three-generator topology. The unused third traffic class retains its minimum floor; it is not represented as a third measured stream.

## Input workload and quality ladder

Each nominal input frame is selected from the original generated clip at its12fps media time. Requested application cadence varies between3 and12fps using waves, seeded bursts, steps or faster unfamiliar changes. Repeated or skipped reference indexes are possible; distinct input and transmitted sequence IDs separate those effects from network loss. Abrupt changes are intentional: real application demand need not change smoothly.

Every source increments a nominal_wire_bytes counter using the original frame's calculated datagram cost, even if adaptation later lowers JPEG quality or intentionally skips transmission. This is observed application accounting of synthetic demand, not measured network throughput. The emitted counter counts successful actual data-datagram sends. Estimated wire cost adds66bytes per datagram to the UDP payload, as in the earlier prototype; it is not Wi-Fi airtime/retransmission accounting.

A frozen manifest contains SHA256 hashes and actual JPEG sizes for four variants of every reference frame:

| Level | Resolution | JPEG setting | Meaning |
|---|---|---|---|
|0|240x135|q30|Smallest safe profile|
|1|360x202|q40|Reduced resolution|
|2|480x270|q55|Full resolution, more compression|
|3|480x270|Original q80 bytes|Exact original generated JPEG|

The sender chooses the highest level fitting86% of its current feedback budget at the wanted cadence. It can reduce cadence if even the minimum variant does not fit. Quality decreases immediately; increases are limited to one level per second. Packet-gap feedback above2% or recent whole-frame ACK p95 above350ms reduces the effective budget by20%. These are declared engineering thresholds, not optimised/approved application requirements. Every intentional skip, selected level and actual send is logged. There is no filler traffic to manufacture a bitrate.

## Configured capacity and allocation

The root experiment runs only on verified nextgen-pi4 eth0 and uses the existing exclusive shaper ownership guard. Capacity stages use the controller's own monotonic elapsed time after a start barrier:

| Scenario | Stages relative to requested duration |
|---|---|
|capacity_drop|10 initially,4.5 at25%,10 at67%|
|busy_link|10 initially,3.5 at20%,7 at70%|
|recovery|10 initially,4.5 at25%,10 at75%|
|steady|10 throughout|

HTB child ceilings follow the actual parent cap. Video classes have equal priority1; management/default has priority0 and a1Mbit/s floor. Video floors sum to cap-1, with a0.4Mbit/s minimum for each configured class. HTB remains work-conserving, but the source's conservative quality budget can leave unused capacity. The two-source scenarios may be underloaded, particularly capacity_drop; they are functional comparisons rather than proof of a congested three-generator workload.

Fixed uses equal weights among active sources. Reactive uses the latest consecutive-report nominal demand. ML uses its approximately next-second demand forecast. Ordinary requested-floor changes are limited to0.3Mbit/s/class/update, about every0.8seconds. Capacity changes take precedence and can reset floors immediately. Actual tc floors, ceilings, priorities, counters and stage transitions are collected independently; requests are never presented as applied measurements.

## Feedback and timeouts

Quality feedback is sent every roughly200ms from the Windows receiver to each source socket. Run token, stream, expected peer, increasing control sequence and bounded values must match. Missing feedback for1.5seconds selects quality0 and at most4fps. A fresh message restores normal adaptation; quality rises gradually. The controller separately returns to equal floors if increasing valid budget requests stop for2.5seconds. All root sessions have bounded systemd/runtime guards and restore the pre-experiment qdisc after exit.

The recovery scenario pauses only Pi2's application data at30–42% of the source duration and suppresses control/budget updates at52–66%. It does not disconnect Wi-Fi, remove power or claim to test an electrical failure. Source-local pause/resume and stale/restored events, receiver gaps and actual controller fallback decisions are separate evidence. Quality-recovery time uses two timestamps on the same source clock. The start barrier reduces launch skew; no perfect synchronisation or cross-host one-way delay is claimed. The controller wall clock is known to differ from the laptop's clock.

A Windows process-held byte lock excludes overlapping challenge runs/suites and releases on process exit. C1 ownership guards independently reject overlapping shapers. The dashboard keeps SSH reachability, power readiness, application activity and stale measurements distinct. Node reconnect profiles remain the existing network component. Physical board disconnection/reboot recovery still requires a separate safe hardware test.

## Wire and integrity

NGC2 identifies fragmented JPEG datagrams, separate from the earlier NGV1 protocol. Maximum UDP payload1200bytes. Fields include run token, stream, quality level, frame sequence, reference index, packet sequence, fragment index/count, full size, CRC32, source-local stamp and current nominal-rate label. ACKs echo a known transmitted sequence/stamp; RTT is computed on that sender only. Reports/hello/control use distinct message prefixes. Reassembly is bounded, deduplicated and rejects mixed metadata; a frame must pass CRC and the selected variant's SHA256 before display. Hash integrity is distinct from fidelity to the original and from delivery success.

## Measurements and browser observation v2

Final missing packets/frames reconcile source logs against unique receiver sequence IDs. Input frames, intentional skips, sent frames and complete received frames are reported separately. Codec PSNR is computed against the decoded original reference at the original resolution, after resizing the selected variant; it excludes missing frames and is not an overall QoE score. An exact original has no finite-error PSNR value and is labelled explicitly.

The canvas pairs a stored original with the same source index as the latest complete received image. It intentionally synchronises references for visual quality comparison, while loss, missing frames and sequence IDs expose delivery gaps separately.

Browser v2 counts a new received sequence only after JPEG decode and a requestAnimationFrame canvas draw, while the document is visible and at least60% of the canvas intersects the viewport. This observes canvas draw operations; it does not measure compositor presentation, screen refresh, glass-to-glass delay or human perception. Off-screen/background time is excluded and logged separately. Startup begins when that preview is observed. A freeze is visible active time beyond500ms without a new drawn sequence after the first draw; timers sample approximately every50ms, so event durations have timing/scheduling uncertainty. No freezes accrue after the bounded active observation window. At least1second of visible v2 time is required for aggregate browser metrics. Headless, short and unversioned observations remain missing/excluded from those aggregates, not zero. Old v1 document-visible-only draws are retained with their weaker meaning.

## ML and comparison protocol

A separate challenge-demand random forest uses three consecutive past nominal-demand rates. It does not consume future workload schedules, future capacity, seed/phase or test labels. Its target is the actual nominal-counter difference over the next at-least1second report interval (maximum1.75seconds). Report gaps reset feature history. This target differs from both the original command RTT predictor and the earlier emitted-video-demand predictor; models and result roots must not be mixed.

Collection plan CH_DATA_20261205 was saved before collection. Two whole runs train (waves/bursts), two validate (new waves/bursts seeds), and two test (unfamiliar steps/fast changes). A48-tree forest chooses depth3 or5 using validation error only; minimum leaf8 and seed20261205 are fixed. Native sklearn and portable JSON inference are compared. Persistence, trend and training-mean errors are retained. The frozen model is not retuned on the held-out results.

The comparison plan contains2 scenarios x3 paired seeds x3 policies=18 runs,30seconds each in the saved pilot. Policy order rotates cyclically across seeds. Topology, duration, inputs and model hash remain fixed. Mean/min/max across whole runs and individual records are exported;3 runs per cell do not establish statistical or industry-wide superiority. Power/identity/cleanup/evidence failures are excluded explicitly; network loss or poor policy performance alone is not a reason to discard a run. The dashboard can stop an in-app comparison after its current bounded run. Resume preserves completed runs and failed attempts, using a new attempt ID only for excluded/incomplete runs. Source ZIPs are captured per run because software evolved during development.

## Operation and outputs

Run scripts/start-dashboard.ps1 -EnableRuns on the configured Windows laptop, enter sudo in that terminal only, then open http://127.0.0.1:8765. The new homepage is Network Challenge; /video and /traffic preserve previous modes. Select participating generators, scenario, input pattern and policy. Compare all policies uses its declared matrix and the selected topology/duration. Keep the comparison page visible if browser observations are needed. Missing browser observations do not invalidate network measurements.

Raw results: results/challenge/<run_id> (config, source ZIP, sender logs, packet/frame/report/browser logs, controller telemetry/decisions, health, final counts, metrics, audit and self-contained HTML report). Plans/evaluations: results/challenge-studies, results/challenge-model, results/challenge-comparisons. Generated assets: media/challenge-v1. Models/assets/raw files remain outside Git and are delivered through an evidence bundle. No sudo password, private key or hotspot credential belongs in a report or source commit.

CLI examples for the actual configured Windows laptop:

```powershell
# Single bounded healthy-node acceptance
./.venv/Scripts/python.exe -m lab.challenge_study --key C:/Users/ASUS/.ssh/nextgen_lab_ed25519 --mode acceptance --id MY_NEW_ACCEPTANCE --duration 30 --active-streams 1 2
# Start or resume a comparison with the SAME duration, topology and frozen model.
./.venv/Scripts/python.exe -m lab.challenge_study --key C:/Users/ASUS/.ssh/nextgen_lab_ed25519 --mode compare --id MY_COMPARISON --duration 30 --active-streams 1 2
```

Use a new run ID and confirmed machine paths. Other laptops need their actual OS/config checked before using Windows-specific launchers. Tests are labelled fixtures and localhost cases, not hardware measurements.

New collection refuses an existing model output before starting hardware. Use --model-path with a fresh directory ending in model.json to collect/train a separate artifact; existing models are not overwritten.
