# NextGen Network Lab

A Raspberry Pi testbed for mixed traffic generation, application RTT/delivery measurement, and fixed, reactive or experimental ML bandwidth control on a routed Wi-Fi/Ethernet path.

**Hardware:** three Raspberry Pi 4 generators, a fourth Pi 4 hotspot/router/controller, and a Windows 11 Ethernet receiver. The original Pi 5 controller was replaced by a Pi 4. This Wi-Fi testbed does not implement a 5G radio network.

## Verified status

As of **5 December 2026**, all four boards have passed simultaneous routed traffic and sampled power-health checks. Twelve 25-second data runs were collected with all three generators; 699 usable one-second device windows were split by whole runs into training (347), validation (171) and test (181).

The experimental random-forest RTT predictor was trained and exported with numerical parity. Held-out MAE was **7.77 ms**, compared with **7.48 ms** for persistence and **12.79 ms** for the training mean. It did not outperform persistence on MAE. Nine live policy comparisons and a separate engineering actuation test passed delivery/controller/health checks. Prediction replay, priority actuation, fallback and the read-only dashboard were verified. Burst-mode ML inputs were mostly unavailable, so it stayed in fixed fallback. Final team approval and the original repeated research protocol remain pending. No policy-performance improvement is claimed.

![Verified four-Pi network topology](network/topology-four-pi.svg)

## Components

| Component | Behaviour |
|---|---|
| Command | Numbered UDP requests/ACKs; sender-local RTT; on-time, late, timeout and unresolved outcomes |
| Sensor | Periodic numbered UDP messages; separate send/receive records and unique-delivery accounting |
| Bulk | iPerf **2.2.1**, TCP, with separate sender and receiver evidence |
| RTT collector | Recent-window JSON reports, cumulative counters and collector-local receipt timestamps |
| Controller | Fixed/reactive baselines and explicitly selected experimental RTT predictor; hold time, stale-input fallback and decision logs |
| Actuator | Linux HTB/fq_codel classes on verified controller Ethernet, ownership guards and cleanup |
| Telemetry | Actual kernel class/queue/byte samples and locally calculated rates |
| Orchestration | Windows PowerShell/Python deployment, bounded controller execution, collection and validation |
| Recovery | Persistent hotspot/DHCP/routing and generator reconnect timers |
| ML | Causal ACK-batch features, disjoint whole-run splits, baselines, JSON forest export and replay checks |
| Dashboard | Verified per-Pi SSH status, measurements, traffic descriptions and optional bounded traffic controls on localhost |

Pi application/inference code uses the standard library. Laptop training/plotting dependencies are pinned in requirements-ml.txt. iPerf2 and Linux networking utilities are separate system tools.

## Network and service contract

| Network | Controller | Other devices |
|---|---|---|
| Wi-Fi `10.77.10.0/24` | `wlan0: 10.77.10.1` | SSID `NextGen-Lab`; DHCP `.100`-`.150` |
| Ethernet `10.77.20.0/24` | `eth0: 10.77.20.1` | Laptop receiver `10.77.20.2` |

Clients use gateway `10.77.10.1`. The laptop has a return route to `10.77.10.0/24` via `10.77.20.1`. Its ordinary Wi-Fi Internet connection is separate; the lab hotspot provides no Internet/NAT service. Keep USB-C power connected to every Pi: the tested Ethernet cable does not power it.

| Service | Protocol / destination port | Destination |
|---|---|---|
| Command/ACK | UDP `5005` | Laptop; ACK returns to sender source port |
| Sensor | UDP `5006` | Laptop |
| Bulk | TCP `5001` | Laptop iPerf2 server |
| Recent RTT report | UDP `5010` | Controller |

Last verified generator addresses: Pi1 `10.77.10.110`, Pi2 `10.77.10.124`, Pi3 `10.77.10.142`. These are observed DHCP leases, so read current controller leases before a run.

The [schema v1 contract remains a draft](traffic/schema-v1.md). The [implemented profile](traffic/implementation-v1.md) records fields, units and missing-value rules. RTT uses two monotonic timestamps on the same sender; never subtract monotonic clocks across devices to infer one-way delay.

## Automated checks

Python 3.10+ is required; the tested Pi image uses Python 3.13.5. From the repository root:

```sh
python -m unittest discover -s tests -v
```

These 44 checks need no Pi hardware. They use labelled artificial cases and localhost traffic to exercise deadline accounting, delayed/dropped/duplicate ACKs, invalid identities, interrupted runs, controller staleness/hold, subnet/interface guards, shaping reapplication, causal features, missing labels, health rejection, portable-model parity, dashboard origin/token protection, SSH identity/staleness and bounded single-run controls. The optional sklearn parity check skips when training dependencies are absent. They are not network-performance measurements.

## Hardware experiments

The hardware launchers target the tested **Windows 11 laptop and Debian 13 Pi setup**. Read the [four-board handover](network/FOUR-PI-HANDOVER-20261205.md), [hardware checklist](network/HARDWARE-CHECKLIST-20261205.md) and [routed setup/recovery notes](network/ROUTED-HANDOVER.md) before changing settings. AP activation requires proven wired management and preserves existing Wi-Fi profiles.

You need powered and correctly identified boards, Python/iPerf2, your own SSH key access and verified host keys, a compatible Windows iPerf2 executable, and the documented scoped firewall/address/return-route setup. No private keys or Wi-Fi credentials are included here.

On Nimesha's configured laptop, a single-generator fixed run is:

```powershell
./scripts/run-routed.ps1 -PiAddresses 10.77.10.110 -Duration 15 -Policy fixed
```

Use `-Policy reactive` for the reactive baseline. The default provisional threshold is 150 ms. The launcher prompts for the controller's sudo password for that run; it is not stored in configs or logs. It starts a bounded controller session, runs traffic, collects both sides and verifies cleanup. The hotspot/router remains available between runs.

Script defaults match the original laptop. On another Windows development laptop, supply your own paths through the Python CLI:

```powershell
python -m lab.routed --hosts 10.77.10.110 --controller 10.77.20.1 --receiver 10.77.20.2 --duration 15 --policy fixed --key "C:/path/to/your/private-key" --iperf "C:/path/to/iperf-2.2.1-win64.exe"
```

The launcher runs command, sensor and bulk on each selected generator. Confirm another laptop's actual OS/config before applying Windows-specific commands. The 5 December combined acceptance passed with all three current generator addresses; DHCP addresses still need checking before future runs.

For the experimental study, model, feature/label contract and exact reproduction commands, read [the experimental ML protocol](traffic/experimental-ml.md). On the configured laptop, launch the read-only live dashboard with `./scripts/start-dashboard.ps1`, then open `http://127.0.0.1:8765`. Keep dashboard polling off during research collection unless it is part of the protocol. Fixed/reactive remain the baselines; ML requires explicit selection and a supplied frozen JSON model.

The dashboard now also shows independently verified SSH status for every Pi (green connected, red failed, amber checking/stale). To enable its bounded **Start traffic** button, run `./scripts/start-dashboard.ps1 -EnableRuns`; enter the controller sudo password in that terminal once, never in the webpage. It stays in process memory. Choose a profile, policy and 10â€“60 second duration. All four SSH identities/current power checks must pass, only one run may run at once, and real logs are saved/validated by the existing launcher. These interactive runs include dashboard polling and should be kept separate from research collection. The original traffic table at `/traffic` describes synthetic command/sensor/bulk payloads. The default page now runs real stored-video frames, described below. A green SSH indicator does not mean measurements are freshâ€”live versus historical measurements are labelled separately.

## Individual acceptance evidence

Each accepted run requested eight seconds under a 10 Mbit/s parent cap. All 80 commands and 80 sensor messages were received in each run; all commands met the provisional 200 ms deadline.

| Generator | Run ID | Sender bulk Mbit/s |
|---|---|---:|
| Pi1 | `ROUTED_REACTIVE_20261204T174103Z` | 9.435955 |
| Pi2 | `ROUTED_REACTIVE_20261204T171901Z` | 9.412680 |
| Pi3 | `ROUTED_REACTIVE_20261204T165155Z` | 9.338185 |

These runs deliberately used a **1 ms engineering threshold** to exercise priority changes, stale fallback and cleanup. It is not an approved research threshold. Separate runs do not establish synchronized aggregate capacity or policy/ML gain. The [versioned evidence bundle](https://drive.google.com/file/d/1gMz3xtQh-m-yAg_R_7uUuxEbS7rX4pid/view) includes raw records and retained failed attempts.

Latest fixed command/sensor/bulk/management allocations are **2/2/5/1 Mbit/s**; priority allocations are **5/2/2/1 Mbit/s**. Classes may borrow under the 10 Mbit/s parent. Management/default traffic has highest class priority. Earlier archived runs used other budgets and must remain distinguishable. Changing service ports requires corresponding classifier and firewall changes.

## Repository layout

```text
lab/        Senders, receivers, controller, network helpers and launchers
scripts/    Windows setup, generator preparation and run commands
traffic/    Draft schema and service/config templates
network/    Labelled diagrams, checklists, inventory and handover notes
tests/      Contract, failure and network-guard checks
results/    Labelled test fixtures and evidence-location guidance
```

Generated measurements, trained artifacts, controller logs, machine backups, credentials and release ZIPs stay outside Git. [Results guidance](results/README.md) explains per-run evidence. Download the shared evidence bundle as well as source to reproduce a saved model; a Git clone alone does not include it. Nimesha implemented network/controller, traffic/collection and the requested experimental predictor; Lasindu can independently review and extend the ML work, with Shathika reviewing the traffic handover. Team schema/protocol approval and research validation remain unfinished.


## Three-video dashboard (5 December 2026)

Open http://127.0.0.1:8765 after running `./scripts/start-dashboard.ps1 -EnableRuns`. Choose **ML · video-demand forecast** and **Start three videos**. All four Pis must remain powered. The homepage shows independently checked SSH connections, source/received frame pairs, measured traffic, predicted load, applied/requested bandwidth floors, and final packet/frame loss. `/traffic` keeps the original command/sensor/bulk mode.

Three generated scenes are stored on the laptop and respective Pis. This is real fragmented JPEG-over-UDP traffic with no audio. The downloadable MP4 files are reference copies. See [the transport and measurement protocol](traffic/video-demonstration.md) and [verified results and restart instructions](network/VIDEO-HANDOVER-20261205.md).

The new video-demand model forecasts approximately the next second of emitted load from three past measured rates. Six real 30-second runs were split by whole run into two training, two validation and two held-out test runs. Test MAE was **0.05145 Mbit/s**, compared with persistence **0.10029** and trend **0.08783** (303 test examples). This small generated-workload pilot establishes no video-delivery improvement from ML. It is separate from the older RTT predictor, which did not beat persistence.

Ten real video runs completed. The final 20-second ML acceptance received **294/294, 236/236 and 229/229 frames**, with zero missing data datagrams; all complete JPEGs matched the stored references. Zero arrival gaps exceeded 500 ms in that run. These observations do not measure browser playback delay or guarantee future zero loss. Live-model replay using the training report cadence, guarded allocation, stale-update fallback, power checks and shaper removal passed. Raw data, generated media and the frozen model are in the separate video evidence release, outside Git.

On the tested Windows laptop, the project virtual environment contains the dependencies. For another laptop, first confirm its OS/config. Video preview/generation dependencies are in `requirements-video.txt`; ML training additionally uses `requirements-ml.txt`. Pi replay and controller inference use Python's standard library. Download the exact evidence assets/model to reproduce saved hashes; newly generated clips will be new assets.


## Network Challenge: adaptive quality and controlled experiments

The homepage is now **Network Challenge**. The original video demo remains at `/video`, and command/sensor/bulk at `/traffic`. Run `./scripts/start-dashboard.ps1 -EnableRuns` on the configured Windows11 laptop. The dashboard offers controlled capacity stages, wave/burst/step inputs, fixed/reactive/experimental-ML allocation, four JPEG quality levels, intentional frame-rate adaptation, actual browser-canvas observations, recovery scenarios and saved HTML/CSV/SVG reports.

**Current default: Pi1 + Pi2 with Pi3 isolated.** Pi3 undervoltage was detected during a recovery attempt; that attempt is excluded. Nimesha cannot replace its power now. The18-run policy comparison therefore used two generators plus the controller, explicitly labelled throughout. A full three-generator challenge comparison is pending stable Pi3 power. The earlier6 model-collection runs used all3 generators and passed their recorded health checks.

The18-run pilot rotates policy order over3 paired seeds in2 scenarios. All policies share the same quality/fps adaptation. Every accepted run is checked against original source counters, receiver logs, actual tc settings and model-feature history. This small single-site comparison establishes no broad policy superiority; a two-source workload can underload the cap. Source adaptation can leave unused capacity.

The new challenge-demand model forecasts application demand before quality reduction. On unfamiliar held-out step/random inputs, test MAE was **0.34952 Mbit/s**, versus persistence **0.30078** and trend **0.34060** (291 examples). Reactive remains the default. This model is separate from the older emitted-video-demand and RTT models. Predictions alone do not establish delivery gain.

See [the challenge protocol](traffic/network-challenge.md) and [release handover](network/CHALLENGE-HANDOVER-20261205.md). Browser v2 counts new canvas draws only while the document and canvas are visible, with off-screen time excluded; it does not measure physical presentation or glass-to-glass latency. Generated assets, models, original attempts and raw measurements remain in the separate evidence bundle. Laptop dependencies are in requirements-video.txt; Pi replay uses the standard library. Forty-four tests passed; a bounded command/sensor/bulk regression also passed on Pi1/Pi2 plus C1, with real late/timeout outcomes retained.
