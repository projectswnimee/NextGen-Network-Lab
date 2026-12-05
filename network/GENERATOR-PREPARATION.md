# Generator preparation complete — 4 December 2026

Historical individual preparation. See [the 5 December four-Pi handover](FOUR-PI-HANDOVER-20261205.md) for simultaneous operation and experimental ML; the power limitation below no longer describes the current setup.

All three traffic generators and the fourth-Pi4 controller have been configured and individually tested. Because only two power connections are available, the generators were tested one at a time with the controller. This is not a simultaneous four-board acceptance result.

| Device | Role | Last verified lab IPv4 | State at handover |
|---|---|---|---|
| nextgen-pi1 | G1 generator, Pi4B Rev1.5 | 10.77.10.110/24 | Powered; lab connection verified after reboot |
| nextgen-pi2 | G2 generator, Pi4B Rev1.4 | 10.77.10.124/24 | Prepared and safely shut down for the power swap |
| nextgen-pi3 | G3 generator, Pi4B Rev1.4 | 10.77.10.142/24 | Prepared and safely shut down for the power swap |
| nextgen-pi4 | C1 controller, Pi4B Rev1.4 | Wi-Fi10.77.10.1/24; Ethernet10.77.20.1/24 | Powered, hotspot/router ready |
| Windows11 laptop | Receiver | Ethernet10.77.20.2/24 | Attached to C1 Ethernet; link1Gbit/s |

Generator addresses are DHCP leases, not guaranteed permanent assignments. Obtain current addresses from C1's `/var/lib/misc/nextgen-lab.leases` before running experiments. Each generator uses C1 at10.77.10.1 as its gateway. The laptop has a route to10.77.10.0/24 via10.77.20.1. The isolated lab Wi-Fi is NextGen-Lab; the laptop's ordinary Wi-Fi Internet connection is separate.

## Individual acceptance

All generators have Python3.13.5, iperf2.2.1, the current lab source, key-based SSH, Wi-Fi power saving disabled for the lab profile, and the automatic lab-reconnect timer. All14 automated checks passed on each device. G1/G2 use Debian13.7; G3/C1 use Debian13.8.

| Device | Accepted routed run | Commands received | Sensors received | Sender bulk Mbit/s |
|---|---|---:|---:|---:|
| G1 | ROUTED_REACTIVE_20261204T174103Z | 80/80 | 80/80 | 9.435955 |
| G2 | ROUTED_REACTIVE_20261204T171901Z | 80/80 | 80/80 | 9.412680 |
| G3 | ROUTED_REACTIVE_20261204T165155Z | 80/80 | 80/80 | 9.338185 |

Each listed run requested8seconds and used a10Mbit/s parent cap. All commands in these runs were within the provisional200ms deadline. Controller validation confirmed live class changes, stale-report fallback and cleanup. The1ms reactive threshold in these runs was explicitly selected to exercise actuation; it is not an approved research threshold. Throughputs are sender-side whole-connection values. Receiver observations are preserved separately and byte totals reconcile. These separate runs do not establish synchronized aggregate capacity or policy/ML improvement.

C1's hotspot, DHCP, forwarding and Ethernet settings recovered after reboot. Each generator was also rebooted and rejoined the lab, then passed routed ping. G1 recovery was confirmed with a changed boot ID and approximately57.5seconds until management returned; G2 approximately71seconds. Start C1 first and allow up to a few minutes for startup. Full simultaneous cold-start behaviour remains untested.

## Continue using the currently powered pair

Keep C1 and G1 connected to USB-C power. Keep C1's Ethernet cable connected to the laptop. From the project folder in PowerShell, use:

```
./scripts/run-routed.ps1 -PiAddresses 10.77.10.110 -Duration 15 -Policy fixed
```

For a normal reactive baseline, select `-Policy reactive`; the default provisional threshold is150ms. The launcher prompts for C1's sudo password, starts a bounded controller session, runs traffic, collects logs and checks cleanup. It does not store the password in configuration or evidence. Review all validation files rather than treating completed accounting as proof of ideal performance.

## Final combined acceptance — still required

Obtain suitable power for all four boards simultaneously. Power C1 first, then G1/G2/G3. Verify each actual lease and run the launcher with all three addresses, for example:

```
./scripts/run-routed.ps1 -PiAddresses 10.77.10.110,10.77.10.124,10.77.10.142 -Duration 30 -Policy fixed
```

Those are the last verified addresses; replace any that changed. The default launcher runs command, sensor and bulk workloads on every selected generator. If the research protocol needs a different service-to-device assignment, agree and implement that workload plan before research collection. Verify all streams, controller counters, recovery and sustained-load power/cooling with all four boards.

Then freeze the team-reviewed schema and experiment protocol, collect repeated scenarios, and hand the complete real run folders to Lasindu for dataset and ML validation. Earlier short engineering checks are suitable for verifying loaders and accounting, not sufficient to train or validate a useful predictor.

## Files and handover

- `network/device-inventory.json`: current machine-readable device status.
- `network/topology-prepared-all-generators.svg`: labelled diagram; powered and prepared-but-off devices are distinguished.
- `results/pi1-lab-acceptance.json` and `results/pi2-lab-acceptance.json`: individual acceptance and reboot evidence.
- `results/raw/<run_id>/` plus `results/controller/<run_id>/`: source/configuration, sender/receiver records, applied decisions, telemetry and validation.
- `network/ROUTED-HANDOVER.md`: earlier routed-pair stage details, recovery and tool explanations.

Schema v1 remains a draft pending team approval. Application source is under `/home/nextgen/nextgen-lab-v1` on each Pi. Existing user scripts and previous Wi-Fi profiles were preserved. Credentials remain private outside the evidence ZIPs. The shared tracker contains links to the versioned evidence.
