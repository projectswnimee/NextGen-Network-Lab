# Three-video demonstration

This is a separate practical video mode; the original command/sensor/bulk experiment and RTT model remain available at /traffic. It uses real generated footage and real packets. Generated scene content is not a fabricated network measurement.

## Assets and path

Three deterministic eight-second scenes were generated locally: campus road, energy courtyard and warehouse conveyor. Each has 96 frames at a reference cadence of 12 fps, 480 x 270 pixels. JPEG quality80/subsampling2 frames are the transmitted assets. An MP4 reference and a concatenated Motion JPEG reference are also saved on each corresponding Pi and the laptop. The MP4 is an efficiently encoded reference copy, not the container sent over the lab network. Its file bitrate therefore differs from the JPEG-frame streaming bitrate.

The laptop stores all assets under media/video-v2. Pi1 stores stream1, Pi2 stream2 and Pi3 stream3 under ~/nextgen-lab-v1/video-assets/v2. Every frame and MP4 is hash-verified on the Pi before a run. Original generated media is replayed locally from disk; no cameras, third-party footage or live Pi encoding are needed. Source generation uses Pillow, numpy and imageio-ffmpeg on this Windows laptop; Pi replay uses the Python standard library.

Pi1/Pi2/Pi3 send through C1's hotspot and Ethernet routing to Windows receiver10.77.20.2. Video mode reuses UDP5005,5006,5010 and their existing scoped lab firewall rules. It is mutually exclusive with the older traffic mode. Existing controller shaper ownership guards refuse overlap. The video classifier maps these three ports to three separate HTB classes; management retains a1Mbit/s floor under the10Mbit/s shared cap.

## Transport and variable load

This is an experimental fragmented JPEG-over-UDP protocol, not RTP, WebRTC, H264-over-network or a claim of standards-compliant video-conferencing performance. Datagrams are at most1200bytes. Headers include a per-run token, stream ID, frame transmission sequence, source-frame index, packet sequence, fragment index/count, frame length, CRC and sender-local monotonic timestamp. Only expected source IPs and run/stream identities are accepted. Fragment sizes/counts and memory use are bounded. Duplicate packet IDs do not increase received counts. A frame must reassemble, pass CRC and match the stored JPEG SHA256 before display.

The target follows smooth phase-shifted waves, bounded at2.75Mbit/s per source. Estimated wire accounting adds66bytes per datagram for IPv4/UDP and nominal Ethernet wire overhead, including gaps/preamble/FCS. It is an estimate, not Wi-Fi airtime or retransmission accounting. Three maxima total8.25Mbit/s, leaving headroom under the configured10Mbit/s cap for acknowledgements and management. Measured rates can differ because of scheduling and real network behaviour. Being below this cap does not guarantee loss-free Wi-Fi.

Frames are selected from media time and paced according to their actual JPEG sizes. Source sampling can intentionally repeat or skip reference indexes when the transmission cadence differs from12fps. These are not network drops: frame-loss accounting uses the distinct transmitted frame sequence. No filler bytes are added to manufacture a video bitrate. Reports contain actual cumulative sent bytes/packets/frames every roughly0.5seconds. No future planned rate is fed to the demand predictor.

## Measurements

During a run, offered rate comes from sender counters and sender-local elapsed-time differences. Received datagram rate comes from the laptop's local arrival window. Applied class floors/rates are read from the controller's actual tc telemetry. Three clocks are never subtracted to infer one-way delay.

The source/reference image is the latest source index observed in valid data fragments or reports. The received image is the latest completely assembled, verified frame. An entirely lost source announcement can also make the reference view stale. The two views are not secretly synchronised to hide missing frames. Paired display is a JPEG preview rendered locally; its additional preview compression is not used as a network quality metric.

Final metrics reconcile collected sender logs:

- Missing datagrams = successful sender data-datagram sends minus unique receiver data datagrams, by sequence ID.
- Missing frames = transmitted frame sequences without a completely assembled, verified JPEG by the end of collection grace.
- Complete JPEG byte integrity is separate from loss. Zero mismatch among complete frames does not imply good playback.
- Receiver frame rate and gaps are based on complete-frame arrivals, not measured browser rendering. Gaps over500ms are counted between successive completions; this is not a standards-defined playback-freeze metric.
- Whole-frame ACK RTT includes fragment transmission, forward path, assembly/verification and return acknowledgement, using one sender clock. It is not one-way delay or glass-to-glass playback latency.
- During a run, unconfirmed frames are provisional and can include in-flight data/reporting delay. Final loss percentages appear only after reconciliation.

Logs are saved under results/video/<run_id>, including packet CSV, reports, sender frame logs/manifests, allocations/forecasts, health and final summaries. Controller class telemetry and cleanup manifests are under results/controller/<run_id>. Missing samples and failures are preserved rather than replaced with zeros.

## Allocation and prediction

Fixed mode sets video floors3/3/3Mbit/s plus management1. Adaptive mode uses a labelled trend forecast baseline. A separate trained video-demand random forest can forecast the next approximately one-second emitted rate from three past measured rates; it is unrelated to the old command RTT predictor. ML is disabled in the UI until that artifact exists. Live features use consecutive source reports at the same cadence as offline training, resetting after a missing report. Source targets or future wave phase are not model features.

Demand forecasts request proportional video floors with minimum0.5Mbit/s each and a total video floor of9. Ordinary updates are limited to0.25Mbit/s per class per update, at most about once per second. Applied floors can borrow unused capacity up to the shared cap; they are not hard per-video rate ceilings. Stale reports request the fixed target again. Independently, the controller requires increasing request sequences and returns to equal 3/3/3 floors if fresh requests stop for 2.5 seconds. This emergency reset can bypass the ordinary smoothing limit. The graph separates measured offered load, received load, forecast and actual applied floor. Forecast points are shown approximately one second ahead; values originally issued are retained in allocation-history.jsonl.

The pilot plan assigns six30-second real runs to disjoint whole-run train/validation/test groups, two runs each. A32-tree random forest chooses depth3 or5 on validation MAE only. Held-out evaluation includes persistence, the same trend baseline and training-mean baselines. This is a small same-site, generated-workload pilot. Even better bitrate prediction does not establish that ML improves video delivery or beats the work-conserving fixed baseline.

## Operation

Start scripts/start-dashboard.ps1 -EnableRuns, enter sudo only in the terminal, and open http://127.0.0.1:8765. The default page is video mode; /traffic preserves the older experiment. Choose a policy and20–60seconds, then start. Preparation/deployment and collection add time beyond the streaming interval. Only one run may be active. Controls require verified SSH identities and clear current power flags. After completion the page holds the final observed frames and labels historical/idle rates. Raw results remain available independently of the page.

All media files are generated assets and stay outside Git. The release bundle must include them as well as source and original run/config bytes to preserve hash provenance.
