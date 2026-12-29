**[30-minute reserve and exact DVR repair](EXACT.md)**

**[Automatic browser handoff · setup, tests and limitations](AUTOMATIC.md)**

# Three-receiver DVR rehearsal

**Status • local prototype.** Use only with an authorised stream and permission for local buffering and private receiver exchange. The 30-minute mode is separate from the original Rust dashboard's 5-minute mode. It uses Python for cross-platform buffering, Streamlink for stream selection, ffprobe for continuity checks and mpv for the main output. The YouTube player is an off-air preview. Never project the monitor.

    A / Singtel      ┐
    B / StarHub      ├── First intact copy in sequence → 30 min reserve → mpv
    C / Venue Wi-Fi  ┘                   ↓ all copies missing
                           Fresh playlist for the same link
                           ├── History present → verify overlap and timing → refill
                           └── Expired → hold at gap + cue YouTube off-air

## Start

Follow [three active paths](THREE-PATHS.md) for physical setup and [dependencies](LINK-ONLY.md). Use three independent computers, uplinks and power. Keep private Ethernet up between computers. Run these commands in place of the standard trio commands. Substitute B and C on their respective machines.

    # From the Rust project folder on macOS or Linux
    cargo run --release --locked -- --dvr A --guard-ads

    # Direct entry from the project folder on macOS or Linux
    python3 continuity/link_pair.py A --trio --dvr --guard-ads

    # Windows entry
    py -3 continuity/link_pair.py A --trio --dvr --guard-ads

The Rust executable launches the companion from the checkout where it was built. Rebuild after moving. Windows uses the direct Python entry. Hardware and host testing to date is on one Apple Silicon Mac. Confirm every dependency is on PATH. No permanent install or change to networking is included.

1. Join the same link, quality, pairing code and first segment. Check all three operator monitors at http://127.0.0.1:8766/ on their local screens. A fresh join can miss the opening. Check the first spoken phrase.
2. Before the opening, keep one **separate off-air** browser preview at http://127.0.0.1:8766/dvr visible, awake and at live. Verify it starts on the actual programme. Do not seek during calibration. Reload if the player was already delayed, failed, was in an ad or is stuck after network loss. The website must permit embedding and DVR. The video ID is sent to YouTube only for normal viewing. No private link is needed on the command line.
3. With 30 continuous minutes, two matched peers and verified picture and sound, type GO at a common cue. Check A/B/C against real words. Use one source on air at a time. If a marked part is blocked, follow the review procedure below.

## During a dropout

Keep every receiver running and restore **one** route immediately. A long reserve buys time to find a copy. If fresh HLS history covers the gap, the receiver checks a shared segment against the prior bytes, fetches advertised missing parts and checks media timing. A changed encoder, incompatible formats, a missing tail, unmarked substitution or missing history can defeat recovery. The system never invents missing words.

If the gap remains, the receiver withholds later parts. With the preview open, a time-anchored gap triggers a muted YouTube seek about 15 seconds early or 35 seconds early with an estimated clock. The preview tests for advancing playback near the target, then requests pause. Player clocks are approximate. A missed seek, closed tab, disabled DVR, unavailable embed, browser autoplay block or ad can require manual recovery. If the gap is older than the DVR window the player may clamp the position. The YouTube preview cannot write audio into mpv. It does not control the AV switcher.

Monitor privately with headphones. Verify the last full phrase before the gap, rewind slightly more if uncertain, and preview the transition. If the reserve is about to run out, take an approved holding slide until a verified replay is ready. Only take a checked programme output manually. A short repeat is safer than skipping speech. Continue on the checked source and monitor through the final word. Never press Live to recover a gap. Ingest and local playback can resume in the background.

## Ads and review

* The recommended --guard-ads option blocks known marked parts **before** they enter mpv. A cue can be an opportunity for an ad even when no ad is present. Review on the separate player using the phrase and timing. If the indicated part contains programme, type RELEASE followed by its displayed number on each affected computer, e.g. RELEASE 1294783. The command plays the exact part in order. It never drops it. Blocked material requires an operator.
* Leave ads off-air on a preview or holding input. A marker cannot prove two personalised renditions are identical. Do not clear an uncertain part. If a promotion is part of the programme, obtain a clean authorised copy or keep the output held until a verified continuation is available.
* The player stays muted when auto-cued. No code clicks Skip, suppresses advertising, separates YouTube audio or switches the hall. Unmarked or embedded ads can still appear, even with Premium. Have an operator on the switcher and a separate holding slide ready at all times.

## Rehearsal evidence

Two CNA trials gated playlist polls on one Mac for 65 seconds. The embed was online separately. Reconnecting exposed 40 and 35 seconds of missing history respectively. Neither trial restored the missing media to mpv. The first duration-based seek failed. Calibrating from the advancing player fixed the observed issue and re-cued the stored gap. A second trial with the corrected player armed before the loss auto-paused at its target. No audio comparison or physical switch was made on CNA.

A separate accelerated fixture served a 90-minute 1080p programme of spoken numbers. It deliberately offered 32 minutes of HLS history on fresh selection. Each of three readers got all 900 segments in the original order. A's decoded PCM matched the uninterrupted reference. Video rendering, physical links, ad-free audio, automatic handoff, reconnect timing under load and the actual event link remain unverified. Batches waited for refill. The 29m12s case left just 48 seconds of nominal reserve, so do not infer it would play without stalls at the venue. The speech run logged cue metadata without the optional review gate. Separate tests exercised the gate.

To repeat from continuity, use python3 -m unittest discover -s tests -v, node tests/dvr_preview.cjs and python3 tests/dvr_fuzz.py fuzz.json. For public testing, python3 tests/dvr_live.py live.json exposes the local preview at http://127.0.0.1:18771/dvr temporarily. Use a new results directory without a stop-preview file. Only timing and counts are retained. To reproduce synthetic testing on macOS, set LAB to a new empty absolute temporary folder, export it, run python3 tests/make_programme.py "$LAB/media" and python3 tests/dvr_speech.py speech.json. Allow 5 GB. Fixture synthesis uses macOS say.

[YouTube DVR](https://support.google.com/youtube/answer/9296823?hl=en) · [Player controls](https://developers.google.com/youtube/iframe_api_reference) · [Premium limitations](https://support.google.com/youtube/answer/6308116?hl=en)
