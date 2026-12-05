# Historical two-Pi handover — 4 December 2026

The current setup and experimental ML results are in [the four-Pi handover](network/FOUR-PI-HANDOVER-20261205.md). This document preserves the earlier two-board evidence.

Nimesha now implements the network/controller and traffic/measurement components. Lasindu owns the later data/ML work on his own laptop. Remaining two boards were unavailable; the user requested completion of this two-Pi handover.

## Actual pilot: PILOT_20261204T152729Z

Two Pi 4s sent command UDP, sensor UDP and bulk TCP simultaneously to the Windows laptop over Nimesha-5G. No dedicated lab router or shaping policy was applied to this path.

| Measurement | Pi1 (.84) | Pi2 (.68) |
|---|---:|---:|
| Commands sent / unique received | 150 / 150 | 150 / 150 |
| On time / late / timed out | 138 / 12 / 0 | 121 / 29 / 0 |
| Command RTT mean (ms) | 97.476 | 145.912 |
| Command RTT p95 (ms, nearest rank) | 208.862 | 276.734 |
| Sensors sent / unique received | 150 / 150 | 150 / 150 |
| Bulk received bytes | 34,207,032 | 80,210,576 |
| Bulk receiver whole-connection Mbit/s | 16.822464 | 39.495876 |

The late classification uses the provisional 200 ms deadline. Each Pi received all its command ACKs before the 1000 ms timeout. Receiver log: 300 commands, 300 sensors, 154 RTT reports, zero invalid datagrams and zero send errors. Both sensor streams have zero duplicates, missing sequences or observed reorder in this run. These are application observations, not proof of zero Wi-Fi link-layer retransmissions.

Raw evidence: `results/raw/PILOT_20261204T152729Z/`. Receiver bulk values come from `bulk_receiver.csv`; sender rates differ slightly because connection-local durations differ. Do not add whole-run means and call them synchronized path capacity.

A second real launcher test, `PILOT_20261204T153622Z_4655`, requested 8 seconds and also passed accounting and sender/receiver bulk byte reconciliation. Pi1 sent 80 commands and 80 sensors; Pi2 sent 67 commands and 68 sensors. Pi2 recorded one command timeout although all 67 commands reached the receiver. The scheduler deliberately avoids catch-up bursts; configured cadence is best effort, so achieved counts must be used rather than assuming 80. The cause of this pacing shortfall was not established. A later Pi2 health snapshot showed 48.2 C, throttled=0x0 and ample memory; it does not establish conditions during the run. This result remains in the handover rather than being discarded. It is useful for pipeline validation, not a constant-rate performance benchmark.

## Controller and kernel checks

Controller decision logging ran on the laptop, reading real RTT reports. It recorded fixed fallback for missing/stale reports and a priority decision for elevated p95. Decisions were observed only (`applied=false`). The 10 Mbit/s example budgets and 150 ms threshold are provisional, not tuned research parameters.

Linux kernel check `results/component/shaping-check-02`: disposable namespaces and veth link on Pi1; actual generated TCP throughput 9.551930 Mbit/s under a 10 Mbit/s HTB cap. Command, sensor, bulk and default classes all recorded bytes. Host routes were unchanged and temporary namespaces were removed. This checks classification and a cap, not closed-loop policy gain or the final hardware network. The earlier failed validator run is preserved in check-01.

## What changed on the machines

- A dedicated SSH public key was added to both Pi accounts. Its private half stays only on Nimesha's laptop.
- New application files are in `/home/nextgen/nextgen-lab-v1`; earlier scripts remain in their original folders.
- Scoped Windows firewall rules `NextGen-Lab-v1-UDP` and `NextGen-Lab-v1-TCP` allow only .84/.68 sources on the selected ports and Wi-Fi interface. The firewall remains enabled.
- Pilot listeners and traffic processes were stopped after collection. No persistent sender or receiver service was installed.
- The working Wi-Fi configuration was preserved. Final network profiles were not applied to either generator.

## Acceptance still required

1. Team review of schema, ports, workload values and metric definitions. The schema remains DRAFT.
2. Verify G3 and C1 identities, model, OS, interfaces and radio capabilities when powered.
3. Build and validate the two-subnet hotspot/Ethernet path, DHCP, return route, firewall, reboot/recovery and packet path.
4. Integrate live controller shaping on C1 and verify fixed/reactive changes and rollback using counters.
5. Collect repeated final-topology experiments with a frozen protocol; then Lasindu performs dataset/ML validation.

Start with README.md for rerunning the current pilot. Begin final hardware integration only after obtaining the remaining boards. No full-project completion or ML performance claim is implied by this handover.
