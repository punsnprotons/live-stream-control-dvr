# FC · YouTube-only rehearsal

    One authorised live link
      ├─ Carrier 1 → laptop A · 30 min in RAM → mpv → switcher A
      └─ Carrier 2 → laptop B · 30 min in RAM → mpv → switcher B
                       A ↔ B over private Ethernet

Keep both ingesting, both outputs previewed, only one audio path on air. The two carriers, laptops and power paths must actually be independent. Keep the local link working when either modem goes down. Reserve venue Wi-Fi or a third carrier for manual recovery. A single hotspot shared at rehearsal only proves the controls.

**Limit** · Neither receiver can recover missing speech once both miss it and it leaves the accessible playlist. The app holds at the first gap. A buffer gives time to respond. It cannot extend the history available from YouTube. No DVR, source archive, cloud, VPN, router changes or broadcaster assistance assumed. Use only where viewing, local buffering and transfer between the two authorised playback machines are permitted.

## Before the rehearsal

1. Use Python 3.11+, Streamlink (tested 8.6.3), FFmpeg including ffprobe, mpv (tested 0.41) on PATH. Run from this folder. Substitute py -3 on Windows. Only macOS ARM64 tested. Streamlink must expose a compatible, muxed H.264/AAC transport stream on both machines. No login or access-control workaround. A browser-playable link may be incompatible.
2. Use the same quality. Default per-machine media budget is 4096 MiB. At 7 Mb/s, 30 min takes about 1.6 GB before overhead. Keep ample free RAM beyond this, disable sleep and notifications, test mains failure on battery. Media buffers are process memory only, subject to OS paging. Restart loses them. Treat terminal screens and local process arguments as sensitive.
3. Provision a trusted private wired path between laptops. The prototype uses two authenticated loopback endpoints. If approved SSH access already exists on A, run this on B using A's wired address. Verify host identity and loopback-only forwarding. Leave the terminal open. No public port or shared internet route is needed. This physical tunnel remains untested.

       ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:8781:127.0.0.1:8781 -R 127.0.0.1:8782:127.0.0.1:8782 operator@A_WIRED_IP

4. Start both before the first word. Run the matching command on each. Use --quality 720p on both if needed. Enter the same direct video URL privately. Pass A's one-time code and first sequence to B in person.

       python3 link_pair.py A
       python3 link_pair.py B

5. Open http://127.0.0.1:8766/ locally on each machine. Check FEED ONLINE and PEER MATCHED, the same first sequence, both outputs and console routing. Pairing requires two common direct segments with matching bytes. If either timeline disagrees, investigate. Never force a join. The first sequence is the oldest item seen by A. Check the opening was actually received. No earlier history is assumed.
6. **Cue only when both show 30 continuous minutes and no warnings.** Type GO together on each laptop. mpv opens on cue. Allow a lead-in to verify the opening before switching. Operators must track the actual spoken phrase on both outputs. No frame lock or automatic switch. A 10:00 opening gives a 10:30 earliest hall start plus platform delay and setup margin.

## If missing a word is unacceptable

If a longer delay is allowed, add --wait-for-end on both commands. This extra gate requires at least 30 minutes plus a continuous buffer through an explicit end marker on each receiver. A missing segment or missing end marker blocks GO. Budget RAM for the full session including any pre-roll. At 7 Mb/s, 90 minutes uses about 4.7 GB plus overhead. Consider --ram-mib 8192 only with enough free physical memory. This mode is unit-tested only. It checks continuity from the selected start through the playlist end. A human must still verify that the broadcast included the actual opening and closing words.

## Incident drill

| Observation | Action |
|---|---|
| One carrier down | Leave both running. Verify peer repairs climb, sequence advances and headphones stay clean. Restore that carrier. |
| Peer offline | Check Ethernet and tunnel. Both independent feeds must keep advancing. |
| Both down or gap | Restore any independent route immediately. Check the exact missing position using the authorised player if rewind is available. Prepare the holding slide. |
| Hold, crash or output loss | Take the other output only at a verified phrase, backing up slightly if necessary. Otherwise hold. Never jump to live. A hold may resume automatically after refill, so keep output isolated until checked. |
| Broadcast ends | Keep power and players on through the delayed last word. Verify locally. If no end marker arrives, the app may wait indefinitely. |

**Go/no-go** · Rehearse the full duration on the intended network paths and computers. Physically unplug each uplink separately, interrupt the peer link, remove a player, test final words after the broadcast ends, compare reference audio at the console and verify projection. A successful public test cannot verify the event link or guarantee speech continuity if both paths or the source fail.

## Repeat the local tests

Run python3 -m unittest discover -s tests -v. For live tests run python3 tests/link_probe.py live.json then python3 tests/pair_live.py pair.json. Both use the same public CNA test URL. The second expects active live media. These tests gate playlist polls on one machine. They do not toggle system networking or play the live programme.

For the synthetic test on macOS set LAB to a new empty absolute temporary directory with 5 GB free and export it. With mpv, ffmpeg, ffprobe and the Samantha voice available, run the following. Only these synthetic tests write test media.

    python3 tests/make_programme.py "$LAB/media"
    python3 tests/reference.py
    python3 tests/pair_drill.py drill.json

The local HTTP origin exposes five 6-second segments. Two separate outages each block 200 segments. Two damaged responses test rejection. Each batch waits for both readers, so this verifies media order and decoded audio, not wall-clock reliability. A goes through mpv PCM and B is checked by ordered segment hashes. No automatic switch, end-to-end video rendering, physical carrier independence or venue sound is measured here.
