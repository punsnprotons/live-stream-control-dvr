# FC • Legacy browser handoff rehearsal

**The current default is [in-place repair](EXACT.md).** This page describes the old, approximate fallback. Only select it deliberately. It can repeat or omit words.

This mode uses a **single browser output**. It replaces mpv on the selected computer. Use the original mpv mode for a separate backup if desired. The receiver never splices YouTube browser audio into the HLS stream. At a confirmed gap the browser changes players and continues on YouTube DVR.

    Three independent receivers → checked segments → local FFmpeg remux → browser video
                                              ↓ unrecoverable hole after reconnect
                                  play local tail + cue muted DVR
                                              ↓
                                  check progress, then request sound
                                              ↓
                                 stay on the official YouTube player

## Start before the audience arrives

1. Use three independent network paths with their own machines and private wired links as described in [THREE-PATHS.md](THREE-PATHS.md). Keep the hall on the holding source during startup. You need authorised access to the programme, Python 3.11+, Streamlink, FFmpeg and ffprobe on PATH. Use a modern browser supporting Media Source Extensions with H.264 and AAC, YouTube embeds and autoplay. Test the exact browser and audio device. No cloud receiver or changes to networking are required.
2. Start the automatic output on A and ordinary receivers on B and C, entering the same quality, video link, pairing code and first segment. The original 30-minute gate is unchanged. For unattended backup playback, use the same automatic mode on B and C and arm each in advance with its physical output isolated. Otherwise cue mpv backups at startup so they drain their local reserves. Only one output should feed the hall. The commands here run from the repository root.

       # A, macOS or Linux with Rust
       cargo run --locked --release -- --dvr A --auto-handoff --approximate-seek

       # A, direct Python entry for macOS or Linux
       python3 continuity/link_pair.py A --trio --dvr --auto-handoff --approximate-seek

       # A, Windows
       py -3 continuity/link_pair.py A --trio --dvr --auto-handoff --approximate-seek

       # B and C can stay as backup receivers with mpv installed
       python3 continuity/link_pair.py B --trio --dvr
       python3 continuity/link_pair.py C --trio --dvr

3. On A open http://127.0.0.1:8766/programme **once**. Arm automatic playback before the show, confirm browser permissions, keep the page awake and visible, and use browser full screen. The initial live video calibrates the clock and is muted. The browser then disconnects that player. Do not open a second programme tab, refresh the page, seek during calibration or put the computer to sleep. The monitor stays at http://127.0.0.1:8766/. Check all three feeds, the opening, sound routing and mains power. This mode starts playback automatically when all three receivers are paired, the reserve is ready and there are no active warnings. Keep the audience output isolated until the planned start.

## What the code will do on its own

* Keep the local browser playing during the outage. If the other receivers or an advertised history can supply the missing part, continue on the local feed.
* When the outage exceeds the reserve, playback can freeze. A 30-minute reserve cannot recover unheard words if every source missed them.
* On a confirmed gap the receiver flushes local media through the last contiguous segment. With at least five seconds left and a restored connection, it opens a second visible tile for the muted YouTube player. Both pictures will be on the programme screen during preparation.
* The DVR target uses the calibrated programme clock minus the remaining local time and two seconds of overlap. If the reserve has already drained it seeks four seconds further back. Broadcast delay, keyframes and player startup can repeat much more than two seconds. Clock alignment is an estimate. It cannot establish word continuity.
* Verify at least 1.25 seconds of forward progress near the requested position. Ask for sound with about 75 ms of local audio left, check the endpoint and remove the local picture when finished. If the player reports a mute again during takeover, retry once in the first five seconds. The programme stays on DVR. A slow connection or a blocked player can still cause silence.
* Stop on unsafe conditions such as an invalid target, a player error, denied autoplay, a gross clock jump or a seek that cannot be verified in 45 seconds. This is one automatic transition. A second long failure on DVR, machine loss, a closed tab or an unrecoverable source can still require an operator. There is no hardware switcher control.

## Critical limits

**Advertisements and wrong frames can appear.** This mode prioritises automatic continuation. The official embed is on the programme surface while it loads and seeks, even while muted. A player timestamp does not prove the absence of an ad. The automated mode cannot safely combine with manual --guard-ads approval or --wait-for-end, and rejects those combinations. If any ad is unacceptable, keep the operator-reviewed [DVR mode](DVR.md) and a separate holding input until a suitable source is verified. Do not count on Premium to remove every promotion. [YouTube guidance](https://support.google.com/youtube/answer/6308116?hl=en)

DVR must be enabled and cover the delay. The video must permit embedding. A delayed start, changing latency, ads or resets can invalidate clock alignment. No assumption about the event link has been verified. [DVR limits](https://support.google.com/youtube/answer/9296823?hl=en) · [Official player controls](https://developers.google.com/youtube/iframe_api_reference)

## Repeat the public rehearsal

Use an empty results directory. From continuity run the following with the dependencies above.

    python3 tests/handoff_live.py /path/to/results/trial.json 18783 90 65

Open http://127.0.0.1:18783/programme once. The rehearsal is muted, automatically arms and uses CNA Live. After at least five seconds of local playback it rejects playlist and segment reads on all three logical readers for 65 seconds, invalidates the resolved URLs and re-resolves them on return. The standby player is absent during that interval. This does not interrupt the computer's internet access. One output drains to the boundary while B and C retain their received segments. The test finishes after measuring DVR advance for about 90 seconds. For a separate 30-minute rehearsal use 1800 instead of 90. The lab records timing and counters, no live media.

    python3 tests/handoff_report.py /path/to/results/trial.json
    python3 -m unittest discover -s tests -v
    node tests/programme.cjs

The report checks ordering, failed polls on all inputs, local playback duration and DVR advancement. Audio decoding, where reported by the browser, is measured only on the local leg. It cannot prove what the audience heard. Rehearse with the real network devices, monitor and console before relying on this for a live event.

## Audible acceptance test

Use a dedicated output in a rehearsal room. Append `--audio` after the trial parameters, arm once before playback, then leave the output alone. Capture loopback audio across the switch, including at least 30 seconds before and 80 seconds after. When the run has finished, run `python3 tests/replay_reference.py /path/to/results/trial.json`, open http://127.0.0.1:18789/ and capture a separate uninterrupted replay. The replay is for comparison only. Stop other applications' audio. Keep recordings private and temporary.

    node tests/audio_match.cjs switched.wav reference.wav 45.21 -10 40

Replace 45.21 with elapsed seconds from the start of the first recording to localEndAt. Inputs are 24 kHz stereo PCM16 WAVs. Check the alignment scores, inspect every weak 100 ms window and check silence separately. Positive repeat_seconds indicates repeated source time. The method can miss short glitches and does not transcribe words.
