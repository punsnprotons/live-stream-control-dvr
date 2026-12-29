**[Adjustable reserve and automatic DVR repair](EXACT.md)**

**[Automatic browser handoff · setup, tests and limitations](AUTOMATIC.md)**

**[DVR rehearsal · three active paths, automatic refill and off-air YouTube cue](DVR.md)**

**Singtel + StarHub + venue Wi-Fi** · [Three active receivers and DVR recovery](THREE-PATHS.md)

**Only a YouTube link?** Start with [the paired receiver rehearsal](LINK-ONLY.md). The archive design below is a separate source-assisted option.

# 30-minute rehearsal receiver

**Local prototype. Keep Malik’s original controller available separately.** This optional companion uses Streamlink for YouTube selection and mpv for playback. Python manages the reserve so the receiver does not need Linux routing tools, Rust, Unix sockets, Docker or a cloud account.

    Encoder → retained, numbered HLS segments ─┐
                identical optional mirror ────┴→ checks → 30 min in RAM → operator GO → mpv
                                                          gap → retry → hold before gap

## The source decision

Use an authorised, access-controlled event archive. The broadcaster must retain **all** segments from the opening to the final word until the venue confirms completion. Test access from both receivers, including after the encoder stops. Request one continuous H.264/AAC MPEG-TS HLS media playlist starting at the approved opening (sequence 0). A mirror must have the same event ID, timing and exact segment bytes. Two unrelated encodes cannot be combined. Permission to retain the event and provide a URL needs to be confirmed with the organiser. No such feed has been installed or provisioned.

The optional index_archive.py is for the authorised encoder team. It wraps an existing growing local index.m3u8 with numeric .ts files in the same folder. Require atomic file completion, independent video frames at boundaries, immutable files, retained history and a final ENDLIST. Use a new event ID for each run.

    python index_archive.py /path/to/authorised/test-folder UNIQUE_TEST_ID --watch

Deliver the resulting protected.m3u8 and numbered files over an existing authorised HTTPS path. The helper creates no public endpoint, access control, encryption or remote storage. Trusted HTTPS delivery is required. Hashes detect a changed payload relative to the manifest. They cannot establish whether the original camera or microphone captured every word. Do not put private event files in this repository.

## Receiver quick start

Install Python 3.11+, FFmpeg including ffprobe, and mpv. Put executables on PATH. For the optional public YouTube rehearsal install Streamlink 8.6.3. On Windows use py -3 in place of python. On macOS or Linux use python3. Only macOS ARM64 was exercised here.

    python continuity.py --event UNIQUE_TEST_ID --mirror

Omit --mirror for one retained source. Paste the playlist URLs at the hidden terminal prompts. Open http://127.0.0.1:8775/ on the operator display. The dashboard is read-only. The receiver validates segments in memory. After Ready for cue, confirm both feeds and enter GO in the terminal. The mpv window opens on GO. Keep the switcher on the holding source while confirming projection and console routing. Rehearse the opening with a lead-in before taking the output. The dashboard counts bytes delivered to the player, not frames seen in the hall. A hold stops providing new media. It does not switch to a slide. It resumes automatically with 12 continuous seconds available or a complete shorter tail.

Use a second independently connected receiver aligned to the same spoken phrase. Monitor the actual output and rehearse a manual cut. Never stop the only copy on air. Ctrl+C, a crash or power loss clears local RAM. Recover from the retained source using a confirmed --first sequence, with the same startup requirement. For a short remaining tail use an approved separate replay method. Programs shorter than 30 minutes cannot arm. The prototype cannot promise uninterrupted output or survive a laptop failure alone.

### YouTube-only rehearsal

    python continuity.py --youtube --quality 1080p

Use an authorised public or unlisted direct link. It offers only the earliest segment currently advertised by the HLS source. Check the first cue. If the origin drops a segment before either receiver gets it, the affected receiver holds. Browser DVR is separate. The adapter rejects unsupported formats and discontinuities. It does not perform login, bypass restrictions, persist media, repair missing source audio or switch quality automatically. On the sampled public CNA feed six 5-second segments were advertised and two adjacent segments passed in-memory packet checks. No event URL was tested.

### Limits

Default 4096 MiB of buffered payload plus runtime overhead, 32 MiB per part. At 7 Mbps, 30 minutes needs about 1.58 GB before overhead. Verify actual bitrate, available RAM, power, sleep prevention and cooling. The budget can be changed via --memory-mib. If the target cannot fit, the receiver will stay off air. Recovery depends on source history, restart delay, enough sustained capacity and actual availability of a second path. PTS jumps, unknown layouts, extended loss, a full buffer or an unavailable origin may require intervention. The receiver does not configure or bond physical WAN links.

## Reproduce on isolated test equipment

    python -m unittest discover -s tests -v

These use only Python and cover ordering, duplicate data, missing beginning/middle/end, memory limits, timestamp faults, mirror integrity, timeline resets and simulated outages. The accelerated HTTP drill is separate. Set LAB to a fresh temporary folder with 6 GB free. The generator can run on a Mac with the Samantha voice, or supply the ten mono 48 kHz signed 16-bit little-endian digit clips zero.pcm through nine.pcm in LAB. Each clip must be shorter than one second. Generated test media only.

    python tests/make_programme.py "$LAB/media"
    python index_archive.py "$LAB/media" rehearsal90
    python tests/reference.py
    python tests/rehearse.py results --paced

The test opens two routes on one loopback origin. Run only on an idle rehearsal machine. It uses 30× simulated time after accelerated prefill, and decodes to temporary PCM instead of playing over the PA. The fixture has H.264 1080p30 test video and a pair of spoken three-digit numbers every six seconds. The test compares decoded PCM and ordered transport bytes with the source, then saves numeric diagnostics. The results do not establish true WAN independence or real-time venue performance. Delete only the generated temporary media when finished.
