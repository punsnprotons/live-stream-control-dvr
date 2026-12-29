# Changelog

## 0.2.1

- Maintain long startup reserve while applying a configurable 10s/5s recovery threshold once playback advances; verify the MPV property by readback.
- Add Legacy recovery mode and continuity diagnostics (timestamp jumps, A/V deviation/recovery, advancing intervals and peak active-route RTT).
- Include previous gap/outage context in stall and jump events, with extended CSV fields.
- Keep Streamlink retry/download settings and initial cache/memory limits unchanged.

## 0.2.0

- Persistent JSONL events and CSV telemetry, rolling buffer history, stall detection, incident marking, optional audible alerts and fullscreen output selection.

## 0.1.0

- Initial local Rust controller for Streamlink and MPV with interface/route monitoring and buffered playback.

The GitHub packaging revision adds documentation and ignore rules only. Source code and test files match the field-tested v0.2.1 archive. No compiled binaries or new dependencies are included.
