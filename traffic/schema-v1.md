Controller verified 4 December 2026: fourth Pi4, hostname nextgen-pi4, account nextgen; wlan0 10.77.10.1/24 and eth0 10.77.20.1/24. The service/log contract remains DRAFT awaiting team review.

# Service and Log Contract — Schema v1

Status: DRAFT — awaiting team review

Schema version: 1

Draft author: Nimesha

Reviewers: Shathika (traffic), Lasindu (data/ML)

## 1. Purpose

Define shared service endpoints, configuration fields, log fields,

units and accounting rules for the network experiment.

This document proposes a contract. It does not claim that all

services, configurations or measurements already exist.

## 2. Responsibilities and execution locations

| Member | Responsibility | Development location | Execution location |
|---|---|---|---|
| Nimesha | Network, routing, controller and telemetry collector | Nimesha's laptop | Pi 4 controller |
| Shathika | Traffic generators, receivers and raw collection | Shathika's laptop | Pi 4 senders and chosen receiver laptop |
| Lasindu | Validation, metrics, dataset and ML training | Lasindu's laptop | Lasindu's laptop; trained predictor later deployed to Pi 4 |

Devices:

- G1: nextgen-pi1 — Raspberry Pi 4.

- G2: nextgen-pi2 — Raspberry Pi 4.

- G3: nextgen-pi3 — Raspberry Pi 4.

- Controller: nextgen-pi4 — Raspberry Pi 4.

- Final receiver laptop: TBD.

The controller is now a fourth Raspberry Pi 4. Its actual hostname and username require verification; last supplied boot config used hostname nextgen and username nextgen-pi4.

Each member develops independently on their own laptop.

Shared contracts and versioned files are exchanged before integration.

## 3. Shared evidence and missing information

Use the Google Sheet's "Evidence and results" tab.

Relevant evidence IDs:

- LAP-N, LAP-S, LAP-L: laptop information.

- RECEIVER: final receiver ownership.

- G1-NET, G2-NET, G3-NET: current generator addresses.

- C1-SETUP, C1-NET: controller identity and current connections.

- NET-A, NET-B: final hotspot and Ethernet addressing.

- SCHEMA, PORTS, COMMAND, SENSOR, BULK, RTT: service contracts.

- METRICS, FIXTURES, RAW, SUMMARY: analysis and data handovers.

The provider records:

- Actual value or result.

- Versioned evidence/file link.

- Status.

- Actual observation time.

- Remaining questions or missing inputs.

Keep historical addresses and results labelled historical.

Never assume an old IP address is still current.

Do not place passwords or other credentials in the shared sheet.

## 4. Proposed project structure

traffic/

  schema-v1.md

  config/

    command-config.json

    sensor-config.json

    bulk-config.json

    rtt-report-config.json

results/

  fixtures/

  raw/

    <run_id>/

      manifest.json

      command.csv

      command_ack_events.csv

      sensor_sent.csv

      sensor_received.csv

      bulk_client.txt

      bulk_server.txt

      bulk_summary.csv

      rtt_reports.jsonl

Create only files relevant to the services executed in that run.

List expected and actual files in manifest.json.

Keep original measured logs unchanged.

Place derived analysis outside results/raw.

## 5. Shared identifiers

| Field | Type | Meaning |
|---|---|---|
| schema_version | Integer | Value 1 |
| run_id | String | Unique experiment identifier |
| device_id | String | Logical traffic source, normally its hostname |
| observer_id | String | Device recording the observation |
| service | String | command, sensor, bulk or rtt_report |
| fixture | Boolean | true for artificial test/example data |

For sender-side logs, device_id and observer_id normally match.

For receiver-side sensor logs, device_id identifies the sender

while observer_id identifies the receiver.

## 6. Run identification

- Assign one unique run_id before launching an experiment.

- All participants in that experiment use the same run_id.

- Give every repeated experiment a new run_id.

- Use letters, numbers, hyphens and underscores; avoid spaces.

- Record actual start times separately.

- A run_id is an identifier, not evidence of clock synchronisation.

- Fixture run IDs begin with FIXTURE_.

- Fixture files must also explicitly declare fixture=true.

Example identifier only:

FIXTURE_command_check_001

## 7. Sequence numbering

- Command and sensor messages contain an integer seq.

- Start seq at 0 for each run/device/service stream.

- Increment by 1 for every new application message sent.

- Command ACKs echo run_id, device_id and seq from the request.

- The unique message key is:

  run_id + device_id + service + seq

- Preserve duplicate and out-of-order observations.

- A sequence gap alone does not prove permanent loss.

- Application-level command retries are disabled in the proposed

  initial version; any future retry mechanism needs explicit rules.

- iPerf bulk traffic is not modified to carry custom seq fields.

  Identify its summaries using run_id, device_id and interval_id.

## 8. Timestamps and units

- Measure elapsed durations using monotonic time on one device.

- Store monotonic timestamps as integer nanoseconds.

- Monotonic timestamp field names end in _mono_ns.

- Do not directly subtract monotonic timestamps from different devices.

- Record human-readable timestamps in UTC ISO 8601, ending in Z.

- UTC timestamps alone do not prove clocks are synchronised.

- Record timestamp units and clock sources in the manifest.

| Quantity | Unit / representation |
|---|---|
| Monotonic timestamp | Integer nanoseconds |
| UTC timestamp | ISO 8601 UTC |
| RTT, timeout, deadline, report age | Milliseconds |
| Payload and transferred data | Bytes |
| Message rate | Messages per second |
| Test duration and measurement interval | Seconds |
| Throughput / goodput | Decimal Mbit/s |

1 Mbit/s = 1,000,000 bits/s.

Use explicit unit suffixes in field names where practical.

## 9. Endpoint and protocol agreement

The following transports are proposals for review.

| Service | Proposed transport | Destination | Destination port |
|---|---|---|---|
| Command and ACK | UDP | Command receiver on chosen laptop | TBD |
| Sensor | UDP | Sensor receiver on chosen laptop | TBD |
| Bulk | TCP using iPerf2 | Bulk receiver on chosen laptop | 5001 proposed |
| Recent-RTT report | UDP carrying JSON | Collector on Pi 4 | TBD |

TCP 5001 was used in preliminary tests.

Its final use must be confirmed by the team.

- Addresses and ports come from configuration.

- Server listening port, client destination port and firewall rule

  must agree.

- Temporary client source ports may be assigned by the OS.

- No controller web API is assumed by this contract.

- Record final source/destination interfaces and network path.

- Confirm the chosen ports are available before integration.

## 10. Command messages and ACKs

A command request contains at least:

- schema_version

- fixture

- run_id

- device_id

- service="command"

- seq

- payload

The receiver validates the identifying fields and returns an ACK

to the request's source address and source port.

The ACK contains at least:

- schema_version

- fixture

- run_id

- device_id: copied from the request

- seq: copied from the request

- ack_sender_id: receiver identity

- message_type="ack"

Reject or separately record malformed or mismatched messages.

## 11. Command RTT and outcomes

At the command sender:

- Record send_mono_ns when sending the application message.

- Record ack_mono_ns when receiving its first valid matching ACK.

- Calculate:

  rtt_ms = (ack_mono_ns - send_mono_ns) / 1,000,000

Configuration supplies:

- deadline_ms: maximum acceptable RTT.

- timeout_ms: maximum ACK waiting period.

Both remain TBD.

Require:

0 < deadline_ms <= timeout_ms

Assign one final outcome per command:

| Outcome | Definition |
|---|---|
| on_time | Valid matching ACK with RTT <= deadline_ms |
| late | Valid matching ACK with deadline_ms < RTT <= timeout_ms |
| timeout | No valid matching ACK within timeout_ms |

Rules:

- late counts as one deadline miss.

- timeout counts as one deadline miss.

- Duplicate ACKs do not add successful commands.

- ACKs arriving after timeout are diagnostic events.

- An ACK after timeout does not replace the timeout outcome.

- A timeout has no RTT value; never substitute zero.

- Preserve diagnostic events without counting commands twice.

- At normal run end, wait for outstanding timeout windows.

- If collection stops early, retain unresolved commands and mark

  the run incomplete.

For a complete run:

sent_commands =

    on_time_commands + late_commands + timeout_commands

deadline_miss_fraction =

    (late_commands + timeout_commands) / sent_commands

If sent_commands is zero, the fraction is unavailable.

Do not describe RTT as one-way delay.

## 12. Proposed command log

command.csv is recorded on the command sender.

One final row per command, after its outcome is known:

| Field | Type |
|---|---|
| schema_version | Integer |
| fixture | Boolean |
| run_id | String |
| device_id | String |
| observer_id | String |
| service | String: command |
| seq | Integer |
| send_mono_ns | Integer |
| ack_mono_ns | Integer or unavailable |
| payload_bytes | Integer |
| deadline_ms | Number |
| timeout_ms | Number |
| rtt_ms | Number or unavailable |
| outcome | on_time, late, timeout or unresolved |

unresolved is permitted only for incomplete runs.

Preserve exceptional ACK observations separately in

command_ack_events.csv:

- schema_version

- fixture

- run_id

- device_id

- observer_id

- seq

- receive_mono_ns

- event_type

- diagnostic_detail

Proposed event types:

- duplicate_ack

- ack_after_timeout

- unmatched_ack

- malformed_ack

## 13. Sensor messages and logs

Sensor messages contain:

- schema_version

- fixture

- run_id

- device_id

- service="sensor"

- seq

- payload

sensor_sent.csv is recorded by the sender:

- schema_version

- fixture

- run_id

- device_id

- observer_id

- service

- seq

- send_mono_ns

- payload_bytes

sensor_received.csv is recorded by the receiver:

- schema_version

- fixture

- run_id

- device_id

- observer_id

- service

- seq

- receive_mono_ns

- payload_bytes

Rules:

- Preserve duplicate and out-of-order receptions.

- Count unique valid messages for delivery.

- Match receptions to actual sender records.

- Use a configured post-send collection window, value TBD.

- Define the accepted run boundary before calculating delivery.

- An unmatched or invalid reception is not a successful delivery.

- Do not calculate one-way delay without verified clock alignment.

sensor_delivery_fraction =

    unique_received_sent_messages / sent_sensor_messages

If sent_sensor_messages is zero, the fraction is unavailable.

Incomplete collection must be flagged.

## 14. Bulk traffic and summaries

Use compatible iPerf2 endpoints for the initial implementation.

- Record the exact client and server commands.

- Save complete client and server output.

- Record tool version, transport, port and requested duration.

- Label bulk traffic as a video surrogate if used for that purpose.

- It is not an actual encoded-video quality measurement.

- Distinguish requested duration from reported measured duration.

- Keep sender and receiver results separately identifiable.

Proposed bulk_summary.csv fields:

- schema_version

- fixture

- run_id

- device_id

- observer_id

- service: bulk

- interval_id

- measurement_side: sender or receiver

- transport

- destination_port

- interval_start_s

- interval_end_s

- transferred_bytes

- throughput_mbps

Prefer exact machine-readable byte counts when available.

If extracting rounded human-readable output, record its precision

and unit interpretation in the manifest.

Receiver application goodput:

goodput_mbps =

    received_application_bytes * 8 / measured_duration_s / 1,000,000

For iPerf summaries, label the value as iPerf-reported throughput.

Do not add averages from offset runs and claim a synchronised

aggregate capacity.

## 15. Recent-RTT report to Pi 4

The command sender reports recent RTT information to the Pi 4

collector. Lasindu reviews the schema for later analysis.

Destination address, port, report interval and summary-window

duration are configuration values, all TBD.

Proposed JSON report fields:

| Field | Type / meaning |
|---|---|
| schema_version | Integer: 1 |
| fixture | Boolean |
| run_id | String |
| device_id | Command sender hostname |
| observer_id | Reporting hostname |
| service | rtt_report |
| report_seq | Integer, starting at 0 per run/device |
| report_send_mono_ns | Sender-local timestamp |
| window_ms | Configured recent RTT window |
| window_ack_count | Included unique ACK observations |
| window_rtt_mean_ms | Number or null |
| window_rtt_p95_ms | Number or null |
| sent_total | Cumulative commands sent |
| on_time_total | Cumulative final on-time outcomes |
| late_total | Cumulative final late outcomes |
| timeout_total | Cumulative final timeout outcomes |
| pending_total | Commands awaiting a final outcome |
| last_valid_ack_age_ms | Sender-local elapsed age, or null |

Summary-window rules:

- Select unique valid ACKs by their sender-local arrival time.

- Include on_time and late ACKs received within timeout.

- Exclude duplicates and ACKs received after timeout.

- Mean and p95 are null when window_ack_count is zero.

- Proposed p95 method: sorted sample at rank ceil(0.95 * N).

- Record the method so offline and live calculations agree.

On Pi 4, record:

- collector_id

- collector_receive_mono_ns

- report fields

- report validity

- stale/missing state

The collector uses its own monotonic receipt clock to measure

time since the last valid report.

It must not subtract report_send_mono_ns from

collector_receive_mono_ns.

Report cadence, staleness threshold and fallback behaviour must

be agreed with Nimesha.

A received report containing no RTT samples is different from

receiving no report.

## 16. Missing values and file conventions

- CSV files use UTF-8, one header row and consistent column names.

- Empty CSV fields represent unavailable values.

- JSON uses null for unavailable values.

- Zero means a measured/count value of zero, not missing data.

- Do not write NaN or Infinity into JSON.

- Preserve integer identifiers and nanosecond timestamps exactly.

- Treat every fixture as artificial data.

- Never mix fixtures into measured-run summaries.

- Preserve malformed input evidence and validation errors.

- Keep raw files unchanged; analysis produces separate outputs.

## 17. Draft configuration fields

The following are required draft fields, not executable configs.

### command-config.json

- schema_version

- fixture

- run_id

- device_id

- receiver_host: TBD

- receiver_port: TBD

- transport: UDP, proposed

- payload_bytes: TBD

- interval_ms: TBD

- duration_s: TBD

- deadline_ms: TBD

- timeout_ms: TBD

- random_seed: value or explicitly not applicable

### sensor-config.json

- schema_version

- fixture

- run_id

- device_id

- receiver_host: TBD

- receiver_port: TBD

- transport: UDP, proposed

- payload_bytes: TBD

- interval_ms: TBD

- duration_s: TBD

- receive_grace_ms: TBD

### bulk-config.json

- schema_version

- fixture

- run_id

- device_id

- receiver_host: TBD

- receiver_port: 5001, proposed

- tool: iperf2

- tool_version: record actual installed version

- transport: TCP, proposed

- duration_s: TBD

- report_interval_s: TBD

- offered_rate: explicit value or not applicable for uncapped TCP

### rtt-report-config.json

- schema_version

- run_id

- controller_host: TBD

- controller_port: TBD

- transport: UDP, proposed

- report_interval_ms: TBD

- window_ms: TBD

- stale_after_ms: TBD

Do not run a config containing unresolved required fields.

## 18. Per-run manifest

manifest.json records at least:

- schema_version

- fixture

- run_id

- operators and participating devices

- chosen receiver identity and OS

- actual source/destination addresses and interfaces

- network topology and active network

- Wi-Fi band/channel/positions when known

- UTC start/end and relevant monotonic durations

- clock sources and synchronisation assumptions

- service config filenames and versions

- software/tool versions

- policy/controller mode and version, if applicable

- random seeds, or explicitly not applicable

- expected and actual log files

- complete/incomplete status

- errors, exclusions and reasons

Do not invent unavailable metadata.

## 19. Validation checks before integration

Use labelled fixtures first.

Verify:

1. All records have schema_version=1.

2. All records for one experiment have the intended run_id.

3. Command/sensor sequence numbering is consistent.

4. Matching ACKs preserve the original identifiers.

5. Known on-time, late and timeout examples are classified correctly.

6. Duplicate and post-timeout ACKs do not double-count commands.

7. Missing RTT remains unavailable rather than zero.

8. Sensor duplicates do not inflate delivery.

9. Incomplete runs are explicitly flagged.

10. RTT reports distinguish empty windows from missing reports.

11. Configured endpoints and protocol/port pairs agree.

12. Every calculated result can be traced to its input records.

Fixture tests do not constitute real network measurements.

## 20. Review and acceptance

Nimesha reviews:

- Final topology and receiver identity.

- Address/configuration handover.

- Service ports and classification requirements.

- Collector endpoint and telemetry/RTT interface.

- Staleness and controller fallback requirements.

Shathika reviews:

- Implementability of senders and receivers.

- Message identifiers and timeout accounting.

- Config fields, workload execution and raw log collection.

Lasindu reviews:

- Types, units and missing-value rules.

- Metric definitions and denominator rules.

- Timing assumptions and fixture expectations.

- Suitability for later validation, features and ML.

The team must agree all proposed rules and required TBD values.

W1-R2-Mon is complete only when:

- Schema v1 is reviewed and agreed by all three.

- Draft command, sensor and bulk config files are saved.

- RTT reporting requirements are agreed.

- File links and review status are recorded in Evidence and results.

This draft document alone does not prove task completion.

