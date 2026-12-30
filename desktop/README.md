# Live Stream Control desktop

**Rehearsal build · Apple silicon macOS 14+ and Windows x64**

## Choose the setup

- **One** · Click **Play on this laptop only**, paste the YouTube Live link and select 5–30 minutes. Click **Start playback**. No pairing or Ethernet connection is required. The player checks for matching YouTube DVR history automatically.
- **Two · event setup** · Use the [two-laptop checklist](../docs/EVENT-PAIR.md). When paired, enter the link on A once. Each receiver can start as soon as its own feed and buffer are ready.
- **Three · optional** · Connect the three laptops to an isolated switch. Use one host. Wait for all screens to show **Trust 3 laptops** and the same code before confirming. B and C start muted. After pairing, no other device has to be online for playback.

If A is absent before sending the link, choose **Play on this laptop only** on the backup and enter the link there. To restore saved pairing after solo playback, stop the local session and click **Connect other laptops**. Switching modes is disabled during playback to protect the reserve. Solo sessions never join another session automatically.

## Two laptops, one link

| A · Primary | B · Backup |
| --- | --- |
| First router via Wi-Fi | Second router via Wi-Fi |
| Host on A | Join as backup |
| Hall output | Starts muted |

Connect A to B with a private Ethernet cable or an isolated switch. Both wired adapters need IPv4 addresses on the same subnet. A self-assigned address can work. Keep both machines powered and awake, with Wi-Fi on. The venue Wi-Fi is a shared standby network.

### First use

1. **Mac** — Extract the Mac ZIP and open **Live Stream Control.app**. **Windows** — Extract the entire Windows ZIP first. Open **Live Stream Control.exe** inside its folder and keep the runtime, app and media folders beside it. These local builds have no Apple notarization or Windows publisher signature. If device policy blocks the app, involve the venue's IT team.
2. Allow local network access on the trusted wired connection. When there is one active wired adapter the app selects it automatically. If several appear, pick the one connected to the switch.
3. Click **Host on A** on one laptop. Leave B on **Join as backup**. If migrating from a saved three-laptop setup, use **Settings → Forget group** on each laptop first.
4. Check the code and laptop count on both screens. Click **Trust 2 laptops** on each. If they differ, check the cables and devices. A saved group keeps its membership when a laptop disconnects.
5. Configure the optional Wi-Fi backup below. When A shows **2 connected**, paste the authorised YouTube Live link on A. Choose 5–30 minutes and 720p or 1080p. For a quiet rehearsal click **Sound on** first and confirm all laptops will start muted. Click **Start playback**.

### Backup timing

Run v0.5.1 on both laptops. Leave the backup muted in the app. After the players verify matching footage, the backup gently adjusts how fast it plays through muted video. A keeps its own clock. No programme audio is skipped or rewound to make the correction. The two-laptop header shows the estimated difference between players. A late join may still miss the opening.

1. Watch for **B within 0.05 s of A** to hold for at least ten seconds. This is a rehearsal target. The estimate excludes HDMI, speaker and mixer delays.
2. If timing is unavailable or the gap exceeds ten seconds, do not switch blindly. Check Ethernet, the stream on both laptops and the reserves. The backup runs independently if reports stop. Corrections apply only to small offsets while B is muted.
3. Before switching, keep B closed on the mixer, unmute in the app and allow about two seconds for sound. Check the next words on headphones. Unmuting ends adjustment. If aligned, change HDMI and mixer together. Use the holding source if uncertain.

### Automatic Wi-Fi backup

1. Save the venue Wi-Fi on **both** devices using system settings. Complete any portal sign-in and confirm video plays. Test that the network can reconnect without prompting.
2. Put A and B back on separate routers. On each laptop, click the sliders → **Automatic Wi-Fi backup**. Select the local Wi-Fi adapter and enter the exact saved network name on Mac or profile name on Windows. **Do not enter a password.** Click **Done**.
3. The setting lasts until you quit the app. To disable it before a session, select **No automatic Wi-Fi switch** and click **Done**. The setting stays local to each device.
4. Once a live playlist has arrived, sustained direct input failure triggers a join request after about 12 seconds of detected failure. A frozen playlist has an additional 20-second grace period. The app retries after 45 seconds if the input remains unhealthy. A successful request does not prove an internet connection. Verify that fresh segments are arriving.
5. The system may require permissions or another login. Both devices can request the same network during a source outage. The app does not force a return to the primary router. Check the active networks before the next session. If the feed never starts, verify connectivity manually.

### Every later session

Both apps remember the pairing. Re-enable automatic Wi-Fi backup after opening them. Replacing a device requires **Forget group** and a new trust check.

### Playback

Each player starts when its own reserve is full and the feed is healthy. Peer sharing requires two matching segments. Backups that join after the original opening has left the live playlist start at the earliest locally available segment and show a warning. Video plays inside the local app on each laptop. The players can start at slightly different times. Keep both apps open.

- **Hall video** — Use an extended display on A. While the reserve fills, click **Hall window**, move the clean video window to the HDMI display and press **F** for fullscreen. A black picture is expected until playback begins. Press **Esc** to leave fullscreen. Closing just this video window keeps playback and audio running.
- **Hall sound** — Check A’s audio output with the AV team before the programme. Route only one laptop at a time. The speaker button below the preview toggles sound on that laptop. Press **M** in the player or hall window to toggle sound. Allow about two seconds for queued audio to drain. The app does not change system volume or override system mute.
- **Backup** — Keep B closed on the mixer. Click **Unmute** on B and check the next words on headphones. If aligned, mute A on the mixer, switch HDMI to B and open B’s channel. Avoid **Stop** on A during handover.
- If the reserve runs out, expect a pause. Automatic recovery requires accessible matching DVR history. Ads may play. A hardware failure requires an operator to check alignment and switch the AV output.
- After the final delayed words, use **Stop** on A and confirm. A disconnected backup can keep playing. Verify both have stopped.
- Closing a laptop's receiver discards that laptop's reserve. An unexpected loss of A does not instruct B to stop.

### Connection checks

Click the connection count or the sliders in the top right to see the laptops, their reserves and the Ethernet adapter. If a peer is missing, verify all Ethernet cables, the selected adapters and local network permission. Discovery uses subnet broadcast on UDP 48542. Peer requests use TCP 48542 on the selected wired address. Do not expose these ports to the internet. No router configuration, SSH tunnel, pairing PIN or cloud account is needed. Give new Ethernet connections time to obtain addresses. The optional Wi-Fi change can affect other applications using the same adapter.

## Local implementation

The desktop reuses the native receiver and player. It sends discovery beacons containing a public device certificate, role preference and port. The group code compares the device identities and roles before trust is saved. Matching pinned certificates are required on both sides of peer TLS connections. Only trusted peers can exchange session data, inventory and media. Each machine stores its own device identity and trusted fingerprints in its local user application data. Never copy that device identity between laptops.

Only the canonical YouTube video ID, quality, delay, starting segment and a fresh session identifier travel in the session descriptor. Each receiver resolves its own stream independently. The desktop never invokes a shell to launch playback.

See [Build notes](BUILD.md) for developer setup. See [DVR method](../continuity/EXACT.md) for the recovery assumptions and prior outage evidence.
