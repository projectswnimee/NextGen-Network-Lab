# Implemented profile v1 — provisional

5 December update: the four-board routed implementation and experimental predictor are documented in [experimental-ml.md](experimental-ml.md). RTT reports add nonoverlapping `new_acks` batches; telemetry availability uses a timestamp after kernel queries. Twelve real data runs and a trained experimental model now exist. The older pilot description below is retained for provenance; the schema still needs team review.

The existing schema-v1.md remains the team-review draft. This file records what the two-Pi pilot actually implemented. Nimesha implemented traffic/measurement as well as controller preparation. Lasindu and Shathika have not yet supplied final schema approval.

Common packet fields: integer schema_version=1, boolean fixture, string run_id/device_id/service. UDP payload is JSON. Command/sensor sequences are integers beginning at zero per run/device/service. ACKs preserve request run_id/device_id/seq and add ack_sender_id/message_type=ack. Receiver-side observer_id identifies the recorder.

JSON fixture booleans are true/false. CSV booleans currently serialize as True/False; loaders must parse them explicitly rather than treating any nonempty string as true. Empty CSV cells and JSON null mean unavailable. Counters and nanosecond timestamps are integers; milliseconds and decimal Mbit/s may be floating point. No authentication or encryption is implemented at the application layer; use the isolated lab network.

Command.csv fields: schema_version, fixture, run_id, device_id, observer_id, service, seq, send_mono_ns, ack_mono_ns, payload_bytes, deadline_ms, timeout_ms, rtt_ms, outcome. Sent logs contain common fields plus seq, send_mono_ns, payload_bytes. Receiver logs contain common fields plus seq, receive_mono_ns, payload_bytes, peer_ip. Diagnostics are in command_ack_events.csv.

RTT JSON reports: common fields plus observer_id, report_seq, report_send_mono_ns, window_ms, window_ack_count, window_rtt_mean_ms, window_rtt_p95_ms, sent_total, on_time_total, late_total, timeout_total, pending_total, last_valid_ack_age_ms. Collector adds collector_id, collector_receive_mono_ns, received_utc. Null window metrics distinguish an empty window. Reports include first matching ACKs within the arrival-time window. Monotonic clocks are never compared across hosts.

The pilot co-locates RTT collector, decision monitor and receiver on Windows. The final design moves collector/controller to C1: configure report_host separately from receiver_host. The baseline reads all devices from rtt_reports.jsonl; latest_rtt.json is merely the most recently received report across all devices, not one report per source.

Default service ports: command UDP5005; sensor UDP5006; bulk TCP5001; RTT UDP5010. The draft configs retain all endpoint fields so each service can be launched through the same CLI. Exact settings are saved per run. Sensor post-send collection grace in the pilot is 1 second after all SSH jobs finish. Sender/receiver startup is coordinated but not synchronized to a shared measurement clock.

Bulk uses unmodified iperf2. Bulk has no custom per-packet seq. bulk_summary.csv currently normalizes sender CSV only and labels measurement_side=sender. bulk_receiver.csv preserves receiver observations separately. The summary validator checks command accounting and sensor reconciliation; bulk completion additionally requires process success and parsed sender results. The handover separately reconciles receiver bulk byte totals with sender totals.

Raw layout is results/raw/<run_id>/collected/<run_id>/<device>/ for sender artifacts, results/raw/<run_id>/receiver/<run_id>/ for UDP receiver artifacts, and bulk_receiver.csv at run root. Run config, hosts, execution status, controller decisions, validation and checksums are at run root. Results are never silently overwritten. No ML-ready feature table or label horizon is assumed.

All implemented field names and units need team sign-off before declaring W1-R2-Mon complete.

Pacing is best effort, with no catch-up bursts after a delayed iteration. Use actual sent records as denominators. Nominal message count, shortfall and scheduling mode are recorded by the latest sender manifest. A complete run means accounting completed; it does not mean the offered load met a strict pacing target, every message was on time, or a benchmark passed a performance threshold.
