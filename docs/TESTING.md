# Acceptance checklist

Before an event, use an authorised rehearsal stream; never deliberately disrupt a production event. Record version, platform, source mode, actual network providers (privately), and elapsed results.

- [ ] Cargo tests and release build succeed.
- [ ] Start 1080p or 720p playback; initial cache grows toward 300 seconds.
- [ ] MPV reports verified 10s recovery threshold after initial playback advances.
- [ ] Monitor reserve near target and check operator dashboard, HDMI and audio.
- [ ] Disconnect primary network while secondary remains available; verify video, audio, route and no sequence gap warning.
- [ ] Restore primary, repeat in opposite direction and confirm recovery.
- [ ] In an isolated rehearsal, simulate a short total connectivity loss, restore and then watch at least six minutes beyond the final warning.
- [ ] Inspect timeline jumps, source warnings, A/V sync, drops and reserve after recovery, not just visible freezes.
- [ ] Mark a test incident, export JSONL and CSV, verify files persist.
- [ ] Verify full shutdown and clean restart. Test fallback receiver.
- [ ] Run an 8–12 hour endurance rehearsal, with actual venue HDMI/audio and realistic network conditions.
- [ ] Review all logs before sharing. Confirm sufficient effective playback reserve.

A successful test requires acceptable visible and audible output and no unexpected segment loss in the single-link failover scenario. Missing content during a total outage is possible despite smooth playback. An observed advancing-interval percentage is not a broadcast completeness guarantee or SLA.
