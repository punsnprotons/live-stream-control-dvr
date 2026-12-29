**[Adjustable reserve and automatic DVR repair](EXACT.md)**

# Three paths • YouTube link only

    A  Singtel 5G ── A receiver ─┐
    B  StarHub 5G ── B receiver ─┼─ Private wired LAN • compare and repair • 30 min delay
    C  Venue Wi-Fi ─ C receiver ─┘                      ↓
                                     Preview A/B/C → ONE output → hall

Keep C receiving from the start. A laptop that is simply connected to venue Wi-Fi cannot repair missed content. This build assumes a third playback computer and local wired communications independent of the three internet links. Each computer uses its own internet path and has its own battery. An operator can switch outputs using the AV switcher. This is a rehearsal prototype. The basic commands below require manual cues. Use the [native DVR instructions](EXACT.md) for automatic playback and history repair. Physical AV switching remains manual.

## Operator checks

Follow the dependency, local use and memory guidance in LINK-ONLY.md. Use the three commands below instead of its two-receiver commands. With approved existing SSH access and host identities verified, establish private forwarding between each pair over wired addresses. Replace login and addresses. Use loopback binding only and keep all three tunnels open. Do not change the default internet route. Physical forwarding has not been tested.

    # From B to A
    ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:8781:127.0.0.1:8781 -R 127.0.0.1:8782:127.0.0.1:8782 operator@A_WIRED_IP
    # From C to A
    ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:8781:127.0.0.1:8781 -R 127.0.0.1:8783:127.0.0.1:8783 operator@A_WIRED_IP
    # From C to B
    ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:8782:127.0.0.1:8782 -R 127.0.0.1:8783:127.0.0.1:8783 operator@B_WIRED_IP

    python3 link_pair.py A --trio
    python3 link_pair.py B --trio
    python3 link_pair.py C --trio

Give B and C the same code and first sequence from A, enter the same link and quality. Check all three dashboards on http://127.0.0.1:8766/ locally, require PEERS 2/2, verify opening, 30 minutes ready and no warnings. Cue all three together. Monitor actual outputs. Never mix the audio from different receivers.

## When all three stop

1. Keep playing the valid local reserve. Restore any one path immediately. Note the last continuous programme position, the last confirmed spoken phrase and a wall-clock reference. Leave ingest running.
2. Check if the reserve boundary advances past the dropout. If a gap remains, use a separate, off-air preview of the same official YouTube player. Check the actual rewind range on the day. It may be disabled or change. See [YouTube DVR](https://support.google.com/youtube/answer/9296823?hl=en).
3. If rewind is available, locate the last verified phrase and cue several seconds before the gap. Use programme cues, not the network outage clock alone. At handoff the desired point may be roughly 30 minutes behind live. Watch for ads, buffering or drift. Monitor privately through headphones. Verify clean picture and programme audio before taking the browser. Prefer repeating a few words over guessing. Continue on that delayed source until a verified switch is possible. Never press Live.
4. If unrecoverable, use a holding slide and wait for a verified replay if available. Keep the holding input ready even during browser playback. The receiver withholds later segments at a gap and can resume after refill. Neither a hardware cut nor ad handling is automatic. Playback can continue past the reserve only if someone actually received the missing interval or a replay is available.

## Before sign-off

Run an uninterrupted full-length rehearsal plus real unplug tests on A, B, C, AB, AC, BC and ABC. Simulate congestion and captive portal expiry, disable peer connectivity, test power failover, player loss, terminal crash, late opening, links without DVR and final words after the broadcast ends. Use separate networks at the venue. Test a 30-minute rewind on the actual link when available. Check every word with a known spoken reference at the console. No event link, physical networks or hall outputs were available in the local test.
