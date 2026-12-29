# Independent playback tests · Desktop 0.5.0

**Event configuration** · [Two laptops](EVENT-PAIR.md), two internet paths, optional Ethernet sharing. The third receiver is optional. Both event laptops must be ready before the audience cue, even though either can play independently.

## Real-time playback on one Mac

Each receiver ran at normal speed against [CNA YouTube Live](https://www.youtube.com/watch?v=-PWMxjBgr0k) at 1080p. The players started muted with a dummy audio device and a five-minute reserve prefilled from actual DVR history. We blocked live playlist reads in software and simulated venue Wi-Fi requests. The physical network stayed connected for the independent reference.

| Receivers | All inputs blocked | Playback | 100 ms audio blocks matched | Video segments matched per player | DVR repairs per player |
| --- | --- | --- | ---: | ---: | --- |
| [1 · Solo](independent-tests/1-report.json) | 5 min 25 s | Paused, automatic restart | 3,650 / 3,650 | 75 / 75 | 59 |
| [2 · Event](independent-tests/2-report.json) | 1 min 25 s | No pause | 11,700 / 11,700 | 119 / 119 | 11 / 11 |
| [2 · Event](independent-tests/2-long-report.json) | 5 min 25 s | Paused, automatic restart | 7,300 / 7,300 | 75 / 75 | 59 / 0 |
| [3 · Optional](independent-tests/3-report.json) | 1 min 25 s | No pause | 17,550 / 17,550 | 119 / 119 | 11 / 11 / 11 |

After the initial link transfer we blocked peer requests until every player emitted decoded audio. All eight player starts in the table reported zero online media peers. The shorter trials also included separate losses on A and B, a simultaneous loss of peer connectivity and two brief interruptions. The longer outages exhausted the buffers. No operator action was needed to resume.

The original two-player long trial exited with a failed assertion because it required both players to retrieve segments from DVR directly. A retrieved 59 by DVR and B recovered 60 via its peer, including one earlier segment. Both players matched all 75 reference segments and 3,650 audio blocks each. A revised validator accepted the saved measurements, requiring at least one direct DVR recovery in the group and a verified recovery route for each player. This was a recheck of the original data. The validator also rejected 28 deliberately invalid measurement variants. The longest intervals between audio reports were 11.1 seconds on A and 7.2 seconds on B. The players can drift relative to each other.

## Late backup and loss of A

In a [separate trial](independent-tests/late-report.json) B joined 4 five-second segments later than A. Both found matching shared footage. B received 5 segments from A. We disconnected A and stopped its player without a group stop. B continued independently, lost its own input for 63 seconds and retrieved 7 segments from DVR. We compared 450 audio blocks on A and 1,550 on B to each player's own starting point. B’s checked window started 20 seconds later in the broadcast. This drill checks continued decoding and recovery into the buffer. Its playback window ends before that later repaired section reaches the decoder.

**Across all five real-time runs, 42,200 audio blocks matched in order.** Counts include separate copies of the broadcast. We checked the size and Adler-32 checksum of each pre-mute stereo PCM block in sequence against independent FFmpeg decoding, plus SHA-256 of each transport segment offered to each player, including two extra segments for decoder lookahead. This can detect missing or repeated audio relative to the source within the tested intervals. It cannot check absent upstream speech or prove a manual AV handover will match the next word.

## Longer outages and limitations

[Seven accelerated solo checks](independent-tests/history-report.json) covered 5, 10, 17, 20, 25, 29 and 35 minute gaps with 15, 22 and 30 minute reserves. These used overlapping windows of 714 segments and a reference of 35,700 audio blocks. Each reconstructed timeline matched its reference by SHA-256 after decoding. These are content checks, not real-time outage durations.

25 desktop tests and 70 continuity tests passed. The local Mac package was checked for solo setup, pairing, starting with B absent and returning to the saved group. The initial live trials ran before a refinement to handling late backups. The late-join trial exercised that refinement. The headless SDL child can log a window-closed exception during intentional teardown after measurement.

**Still to rehearse** · The actual event link, DVR permissions and retention, ads, independent laptops, Windows or Ubuntu runtime, physical router or bonded-device changes, real Wi-Fi login, HDMI and mixer switching. Check B privately before changing sources. Starting at different times can produce an audible gap or repetition on a blind switch.

[Reproduce these checks](../desktop/BUILD.md#live-checks-for-one-to-three-players) · [Operator checklist](EVENT-PAIR.md)
