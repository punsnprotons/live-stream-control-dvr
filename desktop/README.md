# Live Stream Control desktop

**Rehearsal build · Apple silicon macOS 14+ and Windows x64**

## Three laptops, one link

| A · Primary | B · Backup | C · Backup |
| --- | --- | --- |
| Router 1 via Wi-Fi | Router 2 via Wi-Fi | Venue Wi-Fi |
| Host on A | Join as backup | Join as backup |
| Hall output | Keep muted | Keep muted |

Plug all three laptops into one private Ethernet switch. Keep the three Wi-Fi connections independent. The switch does not need internet. Each laptop needs a working IPv4 address on the same wired subnet. A self-assigned wired address can work. Keep the devices powered and awake.

### First use

1. **Mac** — Extract the Mac ZIP and open **Live Stream Control.app**. **Windows** — Extract the entire Windows ZIP first. Open **Live Stream Control.exe** inside its folder and keep the runtime, app and media folders beside it. These local builds have no Apple notarization or Windows publisher signature. If device policy blocks the app, involve the venue's IT team.
2. Allow local network access on the trusted wired connection. When there is one active wired adapter the app selects it automatically. If several appear, pick the one connected to the switch.
3. Click **Host on A** on one laptop only. Leave the other two on **Join as backup**. They receive B and C automatically.
4. Check that all three screens show the same group code. Click **Trust these laptops** once on each screen. Nothing to type or copy. If the codes differ, check the cables and devices first.
5. When A shows **3 connected**, paste the authorised YouTube Live link on A. Choose a 5–30 minute delay and 720p or 1080p. Select the hall audio device in A’s system sound settings, then click **Start playback**. A starts with sound. Both backups start muted. For a silent rehearsal, click **Sound on** before you start and check that A says all three laptops will start muted.

### Every later session

Open the app on the same three laptops. They remember the group, rediscover current addresses and reconnect. Paste the link on A and start. Replacing a laptop requires **Settings → Forget group** on the remaining devices, then a new trust check.

### Playback

Each player starts when its own reserve is full, both peers match and the feed is healthy. Video plays inside the local app on each laptop. The three players can start at slightly different times. Keep all three apps open.

- **Hall video** — Use an extended display on A. While the reserve fills, click **Hall window**, move the clean video window to the HDMI display and press **F** for fullscreen. A black picture is expected until playback begins. Press **Esc** to leave fullscreen. Closing just this video window keeps playback and audio running.
- **Hall sound** — Check A’s audio output with the AV team before the programme. Route only one laptop at a time. The speaker button below the preview toggles sound on that laptop. Press **M** in the player or hall window to toggle sound. Allow about two seconds for queued audio to drain. The app does not change system volume or override system mute.
- **Backup** — Both backups decode video and audio. If switching, silence A at the mixer, check the backup position, click **Unmute** on the chosen backup and route that laptop to the hall.
- If the reserve runs out, expect a pause. Automatic recovery requires accessible matching DVR history. Ads may play. A hardware failure requires an operator to check alignment and switch the AV output.
- After the final delayed words, use **Stop** on A and confirm. A disconnected backup can keep playing. Verify all three have stopped.
- Closing a laptop's receiver discards that laptop's reserve. An unexpected loss of A does not instruct the backups to stop.

### Connection checks

Click the connection count or the sliders in the top right to see the laptops, their reserves and the Ethernet adapter. If a peer is missing, verify all Ethernet cables, the selected adapters and local network permission. Discovery uses subnet broadcast on UDP 48542. Peer requests use TCP 48542 on the selected wired address. Do not expose these ports to the internet. No router configuration, SSH tunnel, pairing PIN or cloud account is needed. Give new Ethernet connections time to obtain addresses. The app never changes system routing.

## Local implementation

The desktop reuses the native receiver and player. It sends discovery beacons containing a public device certificate, role preference and port. The group code compares the three identities and roles before trust is saved. Matching pinned certificates are required on both sides of peer TLS connections. Only trusted peers can exchange session data, inventory and media. Each machine stores its own device identity and trusted fingerprints in its local user application data. Never copy that device identity between laptops.

Only the canonical YouTube video ID, quality, delay, starting segment and a fresh session identifier travel in the session descriptor. Each receiver resolves its own stream independently. The desktop never invokes a shell to launch playback.

See [Build notes](BUILD.md) for developer setup. See [DVR method](../continuity/EXACT.md) for the recovery assumptions and prior outage evidence.
