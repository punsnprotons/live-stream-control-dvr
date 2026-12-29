# Live Stream Control Centre 0.2.1

A local Rust controller for Streamlink and MPV, designed for Ubuntu 26.04. This release retains v0.2.0 diagnostics and adds a runtime recovery threshold and continuity measurements. No VPN, routing changes, automatic restart, or additional Rust dependencies.

## Upgrade without replacing v0.1

Keep the original v0.1 and v0.2.0 folders, executables and ZIPs intact. Extract this ZIP into a separate folder. Stop the earlier controller with Ctrl+C before launching v0.2.1 (both use port 8765). Build and run as the desktop user, not root.

    cd live-stream-control-v0.2.1
    cargo test
    cargo build --release
    ./target/release/live-stream-control

If Rust is missing, install using `sudo apt install cargo rustc build-essential` or use an existing Rust installation. First build may need Internet access for dependencies. Open http://127.0.0.1:8765/ in Chrome and reload the tab after changing controller versions (each run has a new local session token). Streamlink, MPV, FFmpeg, NetworkManager, iproute2 and iputils-ping are prerequisites. The controller prefers ~/.local/bin/streamlink if installed.

Rollback: stop v0.2.1 with Ctrl+C, enter the original v0.2.0 or v0.1 directory and launch its existing release executable. No shared configuration was migrated and no system network settings were changed. Never run both versions simultaneously.

## Operation

Enter an authorised broadcast URL. Choose a resolution actually offered by the stream. Defaults: 1080p, 300s target reserve and four parallel segment download threads. The output follows MPV's normal display selection unless fullscreen and a named display are specified. An optional name such as HDMI-1 must match the actual output; Wayland compositor rules may override it. Verify the hall output before going live. You can still move the window and press f to enter fullscreen manually.

The browser dashboard shows the reserve, recovery threshold/readback, timestamp jumps, A/V deviation and recovery, observed advancing intervals, peak active-route ICMP latency, estimated session uptime, suspected stalls and observed duration, reported missing segments, display name, route and interface status, and rolling cache history (approximately ten minutes). A manual incident note records the local time, playback position, buffer and current IPv4 route. Alerts: amber under 60 seconds, critical under 30 seconds after playback starts. Audio is opt-in and comes from the dashboard browser, not MPV; keep it off on any audio device connected to the hall PA.

## Startup versus recovery buffer (new)

Default: initial target 300s, maximum read-ahead target 330s, recovery target 10s, four Streamlink threads and 1024 MiB cache byte limit. The same MPV startup options as v0.2.0 apply initially. After MPV reports actual progressing playback, the controller sends a single fixed local IPC command to set cache-pause-wait to the selected recovery target and reads the value back. It never explicitly unpauses or seeks. The initial target is approximate; MPV may start early if its cache reaches another configured limit or end of input.

Select 10s to test the proposed fix, 5s for a more aggressive experiment, or Legacy to keep the original threshold throughout the session. The dashboard exposes the status and actual observed MPV property. If a command or readback fails, the state is marked unverified, not assumed successful. No automatic retries or forced resumes occur. Stop and start in Legacy mode if necessary. The controller only opens the player's private local socket; no new remote control endpoint exists.

The aim is to shorten unnecessary rebuffering after a discontinuity if MPV can use the cached data. This does NOT repair missing HLS segments, guarantee continuous playback, guarantee a specific stall duration, or change the five-minute read-ahead target. Runtime property behaviour must be tested on the actual MPV 0.41.0 installation.

## New continuity metrics

- Timestamp jumps: adjacent valid samples within 3.5 seconds, with forward movement greater than expected elapsed time at the reported speed plus 3 seconds, or backwards movement exceeding 1 second. Explicit pause/seek/resync and unknown telemetry are excluded, so some discontinuities can be missed. Normal timestamps are not proof of intact audiovisual content.
- A/V deviation: peak observed absolute A/V offset during eligible playback samples; start tracking at 250ms and record recovery on the first valid sample within 100ms. Gaps or unavailable measurements interrupt the observation without claiming recovery.
- Observed advancing intervals: time-weighted fraction of eligible adjacent telemetry intervals with positive timestamp progress, excluding buffering or jumps from the numerator. Excludes startup, manual pause, seek/resync and unknown telemetry. This is a diagnostic estimate, not video uptime or an SLA.
- Earlier route loss and reported HLS gap timestamps are included in stall/jump events as temporal context, not definitive causation. The gap warning remains visible for the session because cache duration cannot prove continuity.
- Peak active-route ICMP RTT: maximum successful sampled reply on the active interface during session, not YouTube latency.

CSV retains previous columns and appends recovery state, actual observed threshold, timestamp jumps, A/V recovery observations, network latency, advancing interval ratio, last gap/outage elapsed times and MPV seek/pause/buffering/EOF flags.

## Persistent diagnostic recordings

Every controller launch creates a new pair of files under:

    ~/.local/state/live-stream-control/sessions/

If XDG_STATE_HOME is set, its value replaces ~/.local/state. Events are newline-delimited JSON and measurements are CSV. Both contain Unix UTC seconds and a session ID; CSV also contains monotonic elapsed seconds, position, cache, process status, frame drops, AV sync, quality, reported missing segments, stall measurements, active IPv4 interface and link probes. Approximate one-second sampling (IPC or scheduling delays can make intervals longer). Each launch gets its own pair of files; multiple Start/Stop sessions within one launch share the pair but have distinct IDs. The dashboard shows the current paths and recording errors. Use the full export buttons for the current run, or open the files directly (also for earlier launches). Exports above 32 MiB must be opened directly. Files persist after the program exits; remove old sessions manually when no longer needed. No video or audio is recorded.

## Limitations

- Source release: frontend JavaScript syntax checked, Rust compilation and end-to-end playback not verified in the build environment. Run cargo test on the laptop before use. The dependency-free dashboard smoke test can also be run with Node.js: node tests/dashboard-smoke.cjs.
- No true bonding, per-segment failover, automatic restart, congestion management or missing-segment recovery.
- MPV cache duration is approximate, not exact end-to-end delay or a guarantee of contiguous content.
- Suspected stalls are inferred when previously progressing playback does not advance for roughly three seconds. Startup, manual pause, seeking, EOF and unknown telemetry are excluded. Durations are estimates. Source freezes may still advance timestamps and are not automatically detected; use manual incident markers.
- Gap count sums Streamlink's reported sequence gaps, not all lost frames or their duration. Video can look normal until playback reaches the gap.
- Route checks use IPv4 and interface-bound ICMP to 1.1.1.1; a reply is not proof of YouTube access, and policy routing can influence results.
- Logs redact URL-shaped tokens; review before sharing. No root is needed. Dashboard binds only to 127.0.0.1:8765, API uses a random per-launch token. Do not expose HTTP port or MPV socket.
- Five-minute cache can result in total delay above five minutes. It cannot recover segments omitted during a full outage.
- Ctrl+C stops both managed children. If forcibly killed, verify that both playback children stopped. Stop discards the buffer.
- Streamlink settings, startup threshold, cache target and memory cap remain unchanged from v0.2.0. The only new playback change is the local IPC recovery-threshold update described below.

## Acceptance test

1. Run cargo test and cargo build --release successfully.
2. Start an authorised 720p or 1080p live stream with the default 300s and 10s settings. Confirm initial MPV threshold remains 300s until playback advances. Confirm it then reads Verified, MPV reports 10.0s, reserve remains near 300s, chart updates, initial fill contributes no stall, both recordings grow. If unverified, record the event and use Legacy mode.
3. Confirm video reaches the hall display, audio is correct, and dashboard stays on operator display. Test the optional alarm only on a separate operator audio output.
4. Switch each WAN individually, then restore. Confirm visible playback, routes, reserve, and no reported gaps.
5. Reproduce the earlier ~40-second total outage on a test stream after full startup; restore both links and observe reserve and reported sequence gaps. Wait at least another 6 minutes to let playback reach affected content. Compare stall duration, timestamp jumps and A/V recovery with v0.2.0 (18.1s earlier). If no gap is reported, this is not a comparable discontinuity test. Mark anomalies. Repeat once using Legacy setting as control. Never perform this test during the event.
6. Manually pause/resume MPV (space). Verify this does not increment stall count. Do not intentionally drain the reserve during the event.
7. Export JSONL and CSV, check the incident and timestamps. Stop, restart a new session and check counters reset; prior files remain. End and restart controller and check a fresh file pair is created.
8. Run a full-length rehearsal under realistic venue conditions. Keep v0.1 and an independent Chrome receiver available.
