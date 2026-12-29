# Two-laptop rehearsal · 29 December 2026

**Scope** · Real [CNA YouTube Live](https://www.youtube.com/watch?v=-PWMxjBgr0k) at 1080p. Two desktop receiver instances on one Apple silicon Mac. Each resolved and downloaded its own input. Peer transfers used the app’s TLS channels over local loopback. Both players ran muted with dummy audio output. An independent fetch and decode of the same footage supplied the reference.

## Live playback

| Trial | Audio blocks compared across A and B | Wrong or missing blocks | Underruns A / B | Identical segment sequences |
| --- | ---: | ---: | --- | --- |
| [Outages while filling](two-laptop-tests/live-report.json) | 7,200 | 0 | 0 / 0 | Check failed on A and B |
| [Outages while playing](two-laptop-tests/playing-report.json) | 11,700 | 0 | 0 / 0 | A passed, B failed |
| [Repeat with full segment count](two-laptop-tests/repeat-report.json) | 11,700 | 0 | 0 / 0 | 119 of 119 on each player |
| [5 min 25 s without input](two-laptop-tests/exhaust-report.json) | 7,300 | 0 | 1 / 1 | 75 of 75 on each player |

**37,900 checked audio blocks matched in order across both players and all four trials.** This total counts both copies of the broadcast. No mismatched passage was detected within those windows.

The ordinary live trials used a five-minute target. The longer trial blocked both input playlists and the simulated fallback for 325 seconds with five minutes prefilled. Both players paused and resumed automatically. The longest intervals between consecutive audio progress messages were 12.5 and 11.8 seconds on A and B respectively. Each recovered 59 segments through DVR. The five-minute target, actual queued footage, slightly different player starts and the dummy device clock affect timing. Do not use this pause to predict room silence.

The first two trials **failed the combined test**. The initial audit checked two extra five-second transport segments for decoder lookahead at the instant the audio window ended. It did not distinguish a short list from unequal bytes. The updated audit waits up to 30 seconds for all expected segments, including both extra segments, and logs their counts and differing indexes. It keeps the full audio check and the original byte comparison. A passing repeat cannot establish the cause of an earlier failure. At shutdown the headless SDL processes print a window-closed exception when the harness terminates them after recording results. The final two parent tests exited successfully.

- **Input loss.** The test denied live playlist reads, first A, then B, then both for 85 seconds and twice for four seconds. In the individual tests the input returned after the simulated venue request, with a 42-second test timeout. During the longer cut the simulated venue was unavailable. The first trial also recorded two unexpected venue requests around 143 seconds. An upstream delay can trigger the same response as a local outage.
- **What stayed real.** Both native players, the peer protocol, playlist processing, DVR lookup, missing segment validation and reference retrieval ran against the live broadcast. The independent reference could still reach YouTube. The fault injector did not disable interfaces, terminate in-flight downloads or change system settings. A join request from the app was intercepted instead of connecting to a real Wi-Fi network.
- **Audio verification.** Each 100 ms block contains 4,410 stereo sample frames at 44.1 kHz. The test compares the size and Adler-32 checksum of every pre-mute decoded block by position with the uninterrupted FFmpeg reference. An omission, insertion or repeated passage normally changes these values. The test measures decoded content on each player separately. It cannot detect speech absent from YouTube itself, guarantee what a listener heard, or validate a physical switch from one player to another.
- **Segment verification.** SHA-256 over each MPEG-TS segment offered to the native output, in order. This checks transport bytes. It does not compare individual pixels or measure projector latency.
- **Timing.** A reported interval over 500 ms signals a delay between audio progress messages. It is not an exact measurement of room silence. The native output separately counts audio queue underruns.

## Accelerated DVR stress test

[Seven cases](two-laptop-tests/history-report.json) used overlapping windows from the same 714 real YouTube segments (59 minutes 30 seconds). Each reconstruction matched the 35,700 SHA-256 hashes of the separately decoded 100 ms reference blocks. The test verified the segment preceding each gap and inserted the recovered segments in reverse order before reading them in sequence.

| Reserve | Missing footage | Repaired segments |
| --- | --- | --- |
| 30 min | 5, 10, 20 and 29 min | 60, 120, 240 and 348 |
| 22 min | 25 min | 300 |
| 15 min | 17 and 35 min | 204 and 420 |

These checks deliberately drain the reserve before repair. They measure recovered content, not wall-clock recovery speed or pause probability. Footage absent from both receivers and the replay archive cannot be recreated. YouTube availability, account restrictions, ad insertion and DVR coverage may differ for the event.

## Other checks

20 desktop tests, 69 continuity tests, 10 Rust tests and the dashboard, handoff, preview and countdown JavaScript checks passed. The deterministic recovery drill passed 1,400 cases, including damaged audio, missing history, changed addresses, incorrect stream identity and incorrect timing. A separate synthetic Wi-Fi test exercised 2,000 rapid loss cycles. Windows was cross-compiled and the ZIP verified. The Windows app was not run.

## Before opening the hall

- [ ] Run the packaged apps on the two event laptops, with wired Ethernet and different internet routers. Confirm the code and **2 connected**.
- [ ] Test the venue Wi-Fi, including any sign-in, on both laptops. Return to separate routers. Enable the venue profile on each app after launch.
- [ ] During a rehearsal turn off A’s router, verify its Wi-Fi association and fresh video, restore independent paths, then repeat on B. Test both routers down. Check whether venue Wi-Fi can carry two streams.
- [ ] Rehearse a full disconnection, automatic recovery and the offline holding plan. Check the actual event feed for replay availability, permission, ads and the opening cue.
- [ ] Preview B privately. Test the HDMI switcher and audio mixer, monitor the next words through the hall speakers and measure the gap or overlap. Keep the approved offline video on a separate player.

[Operator steps](../desktop/README.md) · [Reproducible commands](../desktop/BUILD.md#live-checks-for-one-to-three-players)
