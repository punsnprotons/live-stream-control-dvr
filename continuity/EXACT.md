# Adjustable playback reserve and automatic DVR repair

**Rehearsal build** · One player stays on air. The receiver can restore missing sequence numbers from a compatible public YouTube Live DVR. If a gap remains, the output waits at the last intact segment. It never estimates the next words by seeking a second player.

    Singtel  ─ A ┐
    StarHub  ─ B ├─ validate in order ─ 5–30 min RAM reserve ─ SDL ─ hall audio + video
    Venue    ─ C ┘          ↑
                  recovered DVR segments

## Choose the initial delay

Use the same `--buffer-minutes` value on A, B and C. The native player accepts whole minutes from 5 to 30 and defaults to 30. Set this before starting the receivers. For a 22-minute delay, run the following on A, replacing A with B or C on the others.

    python3 continuity/link_pair.py A --trio --dvr --auto-handoff --buffer-minutes 22 --muted

The local monitor shows the startup target and an estimate of playable time, including media already queued in the player. It counts only contiguous media up to the first unresolved gap. The player starts once the target is filled and both peers match. A shorter setting reduces the delay and the outage time the audience can ride through without pausing.

## Sound controls

Focus the native player and press **M** to mute or restore its sound. The title bar and status page show the state. **F** toggles fullscreen. Muting changes only this player. Allow about two seconds for already queued sound to drain. Decoding, the timeline and recovery continue. Closing the native window stops this output.

Use `--muted` on a rehearsal or backup receiver to start silently. A muted backup must be unmuted before routing it to the hall. The default is sound on.

## Before the show

1. Use an authorised direct watch link. Verify the exact feed allows the intended use, has DVR enabled and supplies matching muxed H.264/AAC HLS on all three machines. This implementation is specific to public YouTube Live streams with a stable sequence pattern, a programme clock and a compatible DVR history. That addressing pattern can change or be unavailable.
2. Set up the independent uplinks and trusted wired peer connections described in [THREE-PATHS.md](THREE-PATHS.md). Use Python 3.12 with ffmpeg and ffprobe in PATH. Install the receiver packages in a virtual environment with `python -m pip install -r continuity/requirements-native.txt` from the project root. Activate the same environment on launch. The Python entry works without the Linux dashboard. Test on each actual OS, decoder and venue output. A full 30-minute reserve at 7 Mb/s needs roughly 1.6 GB for media per receiver, plus headroom. Check the 4 GiB per-receiver default while rehearsing.
3. Start A and pair B and C using the same opening sequence and pairing code. From the repository root on macOS or Linux use the following commands on their respective machines. On Windows replace python3 with py -3. The optional Rust entry on macOS or Linux is cargo run --release --locked -- --dvr A --auto-handoff.

       python3 continuity/link_pair.py A --trio --dvr --auto-handoff
       python3 continuity/link_pair.py B --trio --dvr --auto-handoff
       python3 continuity/link_pair.py C --trio --dvr --auto-handoff

4. Set the audio and display destinations before connecting. SDL starts automatically on each receiver when its full reserve and two matched peers are ready. The players can start at different times. Keep the computers awake and the receiver processes running. The status page at http://127.0.0.1:8766/ is optional. Close it freely or use `--monitor 0` to disable it. Closing the SDL window stops that output. Only A feeds the hall. Keep B and C physically isolated from the hall until needed. The software cannot switch physical HDMI or PA connections.
5. Allow time for the chosen reserve to fill (1,800 seconds by default). Production starts at the earliest available live playlist segment. An event starting at 10:15 may therefore reach the audience around 10:45. Start all receivers before the first word. A receiver joining late cannot infer the intended opening. Keep all machines running through the delayed final word.

## What happens when every input fails

The existing queue continues. On reconnection the receiver tries live and peer copies. It checks the video identity and DVR availability before requesting earlier sequence numbers. All published entries must agree on a fixed duration and address pattern. The last good segment must match the fresh history byte for byte and agree with the programme clock. The same parser checks all recovered audio and video timestamps and the ordered queue releases each sequence once.

The app does not change routes or control the routers. For uninterrupted playback, a receiver must restore missing media before the playable reserve runs out. When the countdown reaches zero, expect a pause. The player keeps its position and the receiver retries. After it verifies at least 12 continuous seconds from the missing point (or the complete remaining tail), it feeds the same decoder automatically. This adds the pause to the audience delay. The display can continue showing zero while the decoder refills. A successful repair still requires compatible history covering the gap and its preceding segment. The automatic path does not use the old iframe fallback. If media is missing, incompatible or inaccessible, it waits and retries where possible. Playback can freeze or stop. An outage longer than available history, a changed encoder or stream identity, ad substitution, a discontinuity, machine failure or a native player error can require intervention.

**Ads remain possible.** Every received segment plays in order. Recovered history may lack original cue metadata. Exact mode cannot be combined with manual --guard-ads. If any ad is unacceptable, this mode alone cannot meet that requirement. A control-room source capable of holding the output is still needed.

## Native rehearsal with audio

From the repository root on a dedicated test machine, run these commands. Each run needs a new directory. Allow several GB of data, RAM and about 62 minutes. The public CNA Live feed must support the assumed format. This command starts silent. Omit `--muted` for audible rehearsal. No browser or manual cue is required.

    cd continuity
    python3 tests/long_outages.py trial-native 18940 --native29 --muted
    python3 tests/native_report.py trial-native

The test prefills all three readers from the existing 30 minutes of YouTube DVR, starts one SDL output, blocks fresh input to all three for 1,740 seconds, and shuts down the dashboard after checking it once. The local peer services stay online. Only an isolated comparison reader sees live arrivals during the blackout. It cannot supply the players. The same reserve, automatic cue, SDL, peer and exact recovery code runs in the receiver. The test injects the opening reserve, supplies the peer configuration and stops after the comparison window. To abort, create a file named `stop` inside the trial directory. An interrupted trial is not a pass.

The report checks 3,600 seconds in order, including the entire recovered span and another minute. It compares pre-mute stereo PCM checksums at 100 ms intervals as the SDL audio queue drains, a parallel decode of the submitted bytes using one SHA-256 hash per PCM second, and original segment hashes. Timing reflects the device consuming the software queue. The output uses the system default sound device. Press F to toggle fullscreen. There are no pause or seek shortcuts. Verify the venue PA separately. Neither a second machine failure nor physical router changes are simulated here. The test does not verify the final live end marker.

### Muted rehearsal on one Mac

On CNA YouTube Live at 1080p, three software receivers lost input for 29 minutes. The first recovered segment arrived 4.451 seconds after reconnection, with 56.4 seconds of the original reserve left. Over one hour, all 720 segments and 36,000 pre-mute audio blocks matched the reference in order without operator action.

**The timing check failed once.** The longest interval between progress reports was 0.753 seconds against a 0.5-second limit. No underruns were recorded. Repeat with the actual laptops, uplinks and audible venue output before relying on this setup.

## Muted tests beyond the reserve

Run each case separately inside `continuity` on a dedicated machine. Allow about 40, 55 and 75 minutes respectively, plus network and memory headroom. Use a fresh directory per attempt. No operator cue is needed. Set `DVR_HIDDEN_TEST=1` in the environment to hide the muted window. To interrupt a trial, create an empty file called `stop` in its test directory.

    python3 tests/long_outages.py trial-exhaust/15 19241 --exhaust-only 15 --muted
    python3 tests/exhaustion_report.py trial-exhaust/15 15
    python3 tests/long_outages.py trial-exhaust/22 19241 --exhaust-only 22 --muted
    python3 tests/exhaustion_report.py trial-exhaust/22 22
    python3 tests/long_outages.py trial-exhaust/30 19241 --exhaust-only 30 --muted
    python3 tests/exhaustion_report.py trial-exhaust/30 30

| Initial reserve | All three inputs offline | Minimum expected pause |
| --- | --- | --- |
| 15 min | 17 min | 2 min |
| 22 min | 25 min | 3 min |
| 30 min | 35 min | 5 min |

Each test has three prefilled software receivers, one native player and an independent live reference. The local peer link stays connected. The harness closes the monitors and restores internet access on a timer. The receivers perform all media recovery. The audit checks the opening, the full outage span and another minute of programme, including 100 ms pre-mute samples, one-second PCM hashes and segment order. It reports the intentional pause separately from any extra timing irregularities. It cannot verify speech absent from the source, actual loudspeaker output, or hardware failover.

For a separate machine-load test, `--exhaust` runs the three groups together on consecutive monitor ports. This requires nine software receivers, three players and three reference decoders. A parallel trial can exhaust resources and invalidate a reference. Never count a partial comparison as a pass. Run the report with just the trial directory for this mode.

### Results from the muted 1080p rehearsal

| Reserve | All inputs offline | Measured pause | Restart after reconnection | Matching 100 ms blocks | Additional timing flags |
| --- | --- | --- | --- | --- | --- |
| 15 min | 17 min | 133.6 s | 14.5 s | 19,800 / 19,800 | 2 |
| 22 min | 25 min | 184.5 s | 5.2 s | 28,800 / 28,800 | 0 |
| 30 min | 35 min | 304.3 s | 5.0 s | 39,600 / 39,600 | 0 |

Each individual run resumed without a manual cue. The countdown correctly showed the pause. All 1,764 media segments and 8,820 one-second decoded audio hashes matched their references in order. The 15-minute run failed the separate timing check. Progress report intervals reached 0.604 and 0.753 seconds, followed by batches of reports with no extra empty queue. A muted run cannot establish audibility.

The initial concurrent stress test experienced additional stalls and lost two live references. The first standalone 15-minute attempt matched the audio but had additional stalls and an incorrect pause label. The table uses its repeat after correcting the label, plus the individual 22- and 30-minute runs. These checks cover one Mac with simulated network losses and compatible CNA YouTube Live DVR. Repeat on the venue equipment before deployment.

## Optional legacy browser test

For a legacy browser receiver, explicitly add `--browser-output` to `--auto-handoff` and arm the programme tab. The following older rehearsal uses that browser pipeline.

    cd continuity
    python3 tests/full_live.py trial.json 18821 65

Open http://127.0.0.1:18821/programme and arm once on a dedicated rehearsal machine. This uses real CNA 1080p programme media and can transfer several GB. Only the test seeds the opening reserve from previously aired DVR content. Three independent local readers must have the full duration before playback begins. After playback starts, the harness rejects all new playlist and segment reads and discards in-flight responses during a simulated 65-second cut. It clears the resolved addresses on all three readers and continues at normal playback speed through the repaired section. For an early stop create trial.stop next to trial.json. Never treat an aborted run as a pass.

    python3 tests/full_report.py trial.json
    python3 tests/replay_reference.py trial.json

The second command is for a separate verification after the rehearsal. Capture the system audio around the repaired section and record the replay on http://127.0.0.1:18789/ separately. The live test needs no replay tab. Keep recordings temporary and private. For comparison use 24 kHz stereo PCM16 WAVs, Python with NumPy, and replace JOIN_SECONDS with the first missing segment's position in the output recording.

    python3 tests/exact_audio.py output.wav reference.wav JOIN_SECONDS
    python3 tests/check_exact_audio.py
    python3 tests/exact_drill.py
    python3 -m unittest discover -s tests -v

The audio check searches independently every five seconds. It compares every 100 ms with a single fixed alignment and checks for added silence in 10 ms windows. Inspect weak matches and timing changes. A clean waveform comparison on one broadcast cannot guarantee future speech, uninterrupted venue output or perfect video.
