> STAGE SNAPSHOT: G1/G2 have since completed individual lab preparation. See [the latest handover](GENERATOR-PREPARATION.md) for current inventory and remaining work.

# Current routed testbed — 4 December 2026

The two currently powered boards now form a working routed testbed: **Pi3 traffic generator → Pi4 controller hotspot → controller built-in Ethernet → Windows laptop receiver**. Fixed bandwidth control, reactive actuation, telemetry, stale-report fallback, cleanup and reboot recovery have been exercised on this physical path.

Only these two boards were powered together. G1/G2 were tested earlier on home Wi-Fi; they still need their lab Wi-Fi profiles and a simultaneous four-board acceptance run. Four suitable power supplies/cables are needed for that final test. Lasindu's dataset/ML work and team schema approval remain separate, unfinished work.

## Current addresses and equipment

| Role | Verified device | Current network |
|---|---|---|
| G3 sender | nextgen-pi3, Pi4 B Rev1.4, Debian13.8 | wlan0 10.77.10.142/24, gateway10.77.10.1 |
| C1 controller | nextgen-pi4, Pi4 B Rev1.4, Debian13.8 | hotspot wlan0 10.77.10.1/24; Ethernet eth0 10.77.20.1/24 |
| Receiver | Nimesha's Windows11 laptop, Realtek PCIe GbE | Ethernet10.77.20.2/24; return route10.77.10.0/24 via10.77.20.1 |
| Earlier G1/G2 | nextgen-pi1 and nextgen-pi2 | Powered off during this stage; previous home addresses .84/.68 are historical |

Both new boards have Python3.13.5, iperf2.2.1 and key-based SSH configured. The wired link negotiated 1 Gbit/s. G3 boots from /dev/mmcblk0p2; C1's root filesystem was observed at /dev/sda2. USB-C power must remain connected; this Ethernet cable does not supply power in the tested setup.

## Why two subnets

The clients join Wi-Fi SSID **NextGen-Lab**, using subnet **10.77.10.0/24**. C1 supplies DHCP addresses .100–.150 and serves as their gateway. The receiver is on a different subnet, **10.77.20.0/24**, over Ethernet. C1 routes between these interfaces, placing the traffic on a path where its Ethernet egress classes can be measured and controlled. Wi-Fi traffic cannot bypass this controller to reach the Ethernet receiver.

The laptop's ordinary Wi-Fi Internet connection remains separate. No Internet/NAT service is provided on the isolated lab hotspot. The old Windows Internet Connection Sharing configuration was disabled for the relevant adapters, and their previous settings were backed up in results/ethernet-before-*.json. The lab return route is saved in Windows' active and persistent stores by default. Lab firewall rules are restricted to the Ethernet interface, laptop address and lab sources; the firewall was not disabled.

## What was tested

**Fixed:** `ROUTED_FIXED_20261204T164022Z`, requested15s. G3 sent150 commands and150 sensors. All were received; all commands met the provisional200ms deadline and1000ms timeout. Sender bulk throughput was9.310711Mbit/s, under the10Mbit/s controller cap. Raw sender and receiver byte totals reconcile. C1 received76 RTT reports; telemetry confirms all four classes carried bytes. The controller removed its shaping and restored the normal multi-queue root after completion.

**Reactive actuation check:** `ROUTED_REACTIVE_CHECK_20261204T164219Z`, requested15s. Again150 commands/150 sensors, all received and commands on time. Sender bulk throughput9.326519Mbit/s. A deliberately low **1ms engineering threshold** caused a real RTT-driven priority change: command class2→5Mbit/s; bulk5.9→2.9Mbit/s. The parent cap remained10Mbit/s. Telemetry verifies the kernel class rates actually changed. After reports stopped, the controller applied the fixed fallback, then cleaned up. This is a functional actuation check, not evidence that1ms is an appropriate research threshold or that the policy improves outcomes. The normal provisional threshold remains150ms.

**Reboot recovery:** C1 was rebooted and restored its Ethernet address, AP, DHCP service and forwarding. C1 reported57.619s of startup time in its boot analysis; allow up to a few minutes for management access. G3 was then rebooted with C1 already ready, rejoined the lab hotspot automatically and passed all three subsequent pings to the wired laptop. Start the controller first. Simultaneous cold-start behaviour for all four boards remains to be checked.

**Final launcher validation:** `ROUTED_REACTIVE_20261204T165155Z`, requested8s, passed both traffic and controller checks. G3 sent80 commands and80 sensors, all received; all commands were on time. Sender bulk9.338185Mbit/s. Actual kernel rates changed and stale fallback/cleanup passed. The latest policy reserves **1Mbit/s with highest class priority for management/default traffic**. Fixed allocations are command2, sensor2, bulk5, management1Mbit/s; priority allocations are5,2,2,1Mbit/s. All can borrow under the10Mbit/s parent. Earlier runs above used the previous0.1Mbit/s default allocation, so do not merge them as identical configurations.

The preceding launcher run `ROUTED_REACTIVE_20261204T164758Z` is retained as an overall failure: its data reconciled, but the sensor SSH session timed out after its process finished. Management allocation was strengthened, SSH stdin was closed for noninteractive jobs, and keepalives were added before the successful repeat. This does not establish which factor caused the earlier timeout. The latest validator separately records accounting validity and execution success, and requires both for overall acceptance.

G3 now also has an enabled30-second reconnect timer. If the controller AP is absent, it keeps the available fallback connection. When NextGen-Lab becomes visible, it activates the lab profile. Recovery was verified by temporarily activating home Wi-Fi, observing the timer restore the lab profile, and passing routed ping afterward. This supports recovery without erasing saved home/university Wi-Fi. Its service is `nextgen-lab-reconnect`; stop the timer deliberately when you want to remain on another network. The generator preparation helper installs this recovery mechanism on subsequently added generators as well.

Earlier setup failures were corrected rather than hidden: IPv4-only enumeration omitted the initially unaddressed Ethernet interface; Windows route creation rejected an explicitly selected PersistentStore; Wi-Fi power saving/security defaults interfered with the initial client link; the restored Linux mq queue received a new handle that the first repeat-run guard rejected. The final code handles these cases. A failed controller-only attempt is retained where available, and no failed attempt is treated as a successful measurement.

## Rerun one complete experiment on Windows

1. Keep C1 powered and attached to laptop Ethernet. Keep the selected generator(s) powered.
2. Verify addresses. C1 stays10.77.20.1; laptop10.77.20.2. Generator DHCP addresses may change. Read leases with `ssh nextgen@10.77.20.1 'cat /var/lib/misc/nextgen-lab.leases'` using your SSH key options if needed.
3. From this project folder in PowerShell, run `./scripts/run-routed.ps1 -PiAddresses 10.77.10.142 -Duration 15 -Policy reactive`. The default threshold is150ms; use `-Policy fixed` for the fixed baseline. Do not reuse the1ms validation threshold for research without an agreed protocol.
4. Enter C1's sudo password when prompted. It is passed over SSH for that run and is not stored in the config or results. The launcher verifies hostnames, deploys source, starts a bounded transient controller unit, runs the traffic, waits for controller cleanup, then collects and validates both sides.
5. Expect `traffic_ok: true` and `controller_ok: true`. Read the saved validation files even when these pass: a complete accounting run may still contain loss, late ACKs or pacing shortfalls. The controller deliberately observes an idle tail to test staleness, so the launcher waits longer than the traffic duration.

The software uses standard Python libraries; iPerf2 handles bulk traffic. CLI defaults and Windows paths are tailored to Nimesha's actual laptop; teammates can pass their own Python, key and iPerf paths through the Python CLI. They need their own SSH access and must confirm their OS before applying Windows-specific instructions. Do not copy Nimesha's private SSH key between laptops.

## Evidence layout and metrics

- `results/raw/<run_id>/`: exact config, host mapping, sender manifests/CSV, laptop receiver CSV, bulk sender and receiver evidence, reconciliation and checksums.
- `results/controller/<run_id>/`: C1 manifest, actual RTT reports, applied decisions, raw tc class/queue telemetry, controller validation and launcher log where applicable.
- `results/fixtures/`: labelled artificial accounting cases. They are excluded from real measurement claims.
- `traffic/*-config.json` and `traffic/implementation-v1.md`: provisional service/log contract. The schema is still DRAFT pending team sign-off.

Command UDP5005 and sensor UDP5006 are received on10.77.20.2. Bulk uses iperf2 TCP5001 to that laptop. RTT reports use UDP5010 to C1 at10.77.10.1. The collector's unused command/sensor sockets15005/15006 are internal implementation listeners; they are not the experiment services. RTT uses the sender's own monotonic clock. Telemetry rates use differences of C1's own counters/timestamps. No clocks are subtracted across devices.

HTB rates are minimum allocations that may borrow unused capacity up to the10Mbit/s parent cap; they are not independent strict class caps. Priority testing confirms actuation, not ML. The controller is active during launched experiments and removes shaping afterward. AP/DHCP/routing persist independently across reboots.

## Add G1 and G2 later

Keep C1 powered. Power a generator and obtain its current home-Wi-Fi address; its old address is only a hint. `./scripts/add-generator.ps1 -Address <verified-IP> -Activate` verifies its hostname, transfers current source plus the lab Wi-Fi credential privately, and prompts for sudo to add/activate the lab profile. Existing home/university profiles are preserved. Read its new address from the C1 leases. Repeat for the other generator. The preparation helper requires iPerf to be present; it was installed on G1/G2 in the earlier stage.

Then run one workload with all three actual lab addresses, for example `./scripts/run-routed.ps1 -PiAddresses <G1-IP>,<G2-IP>,<G3-IP> -Duration 30 -Policy fixed`. Validate all three streams and C1 counters before collecting research data. Windows rules already cover the lab client subnet on Ethernet; old home-Wi-Fi rules do not determine this path.

## Credentials and recovery

The hotspot credential is stored privately on Nimesha's laptop under `.ssh/nextgen_lab_hotspot.psk`, and on configured Pis under `.config/nextgen-lab/hotspot.psk` with private permissions. It is excluded from shared ZIPs and Google Sheets. Do not paste it into the evidence register.

Manage C1 through Ethernet. If an experiment fails, retain its logs; its bounded transient unit should exit and remove shaping. Inspect `/usr/sbin/tc -s qdisc show dev eth0` and the controller manifest. Do not delete an unrelated qdisc. If an owned shaper state remains, use `lab.shaper.cleanup` with the verified interface/state after inspecting the failure. A stale ownership state intentionally prevents a new run from overwriting an unknown queue.

To return C1 to ordinary home Wi-Fi, stop lab traffic/controller sessions, stop nextgen-lab-dhcp and bring the hotspot profile down, then explicitly activate the saved home profile. Wired SSH remains available. Disable lab autoconnect and restore forwarding deliberately if dismantling the testbed. Original laptop Ethernet settings are saved in the first backup files; later backups reflect progressively applied setup.

Lasindu can now review real routed logs and prepare his pipeline. Final research collection still needs all four boards powered, an agreed protocol, repeated scenarios and schema acceptance. No model training or predictive-performance claim has been made.

Technical references: [NetworkManager Wi-Fi settings](https://networkmanager.dev/docs/api/latest/settings-802-11-wireless.html), [nmcli](https://networkmanager.dev/docs/api/latest/nmcli.html), [Windows New-NetRoute persistence](https://learn.microsoft.com/en-us/powershell/module/nettcpip/new-netroute).
