# Live Stream Control Centre

**Desktop v0.5.1 · One, two or three laptops.** Each player can start by itself, buffer 5–30 minutes and automatically try YouTube DVR when matching footage is available. Use an authorised live link. Playback runs locally without a browser.

**New in v0.5.1** · The muted backup automatically adjusts its timing to match A when the two players verify the same footage. The header shows how far B is ahead or behind. A keeps playing at its normal speed. [Timing results](#desktop-v051) · [Switching guide](desktop/README.md#backup-timing)

| Mode | Start | Recovery |
| --- | --- | --- |
| One laptop | Choose **Play on this laptop only** and paste the link | Local buffer and YouTube DVR |
| **Two laptops · event plan** | Pair A and B, then paste the link once on A | Each has its own buffer and DVR, plus verified peer copies |
| Three laptops · optional | Pair A, B and C before starting | Each can also use either verified peer |

**[Two-laptop event checklist](docs/EVENT-PAIR.md)** · One private Ethernet cable, two independent internet paths, no SSH. If A is unavailable before startup, B can select solo mode and enter the link locally. A failure during playback does not stop B. AV switches the hall picture and sound manually.

The two buffers cover the same programme. A 30-minute reserve gives up to **30 minutes of coverage** and delays the screening by roughly 30 minutes.

[Desktop guide](desktop/README.md) · [Build the apps](desktop/BUILD.md) · [Outage tests](#what-the-live-tests-showed) · [Linux controller](#linux-controller-guide) · [Run the checks](#run-the-checks)

## Desktop rehearsal

The Mac and Windows apps are **rehearsal builds**. This repository contains source and [build instructions](desktop/BUILD.md). A developer prepares the app packages first. Operators can then use them without a terminal or SSH.

| Mode | Platform | How to start |
| --- | --- | --- |
| Desktop app | Apple silicon Mac with macOS 14+ or Windows x64 | [Open the packaged app](desktop/README.md#first-use) on one to three laptops |
| Linux controller | Ubuntu with Streamlink and mpv | [Start the local dashboard](#quick-start-ubuntu) on one laptop with a five-minute default buffer |
| Command-line receivers | Python 3.12 and native player dependencies | [Set up SSH tunnels](continuity/THREE-PATHS.md#operator-checks) and [run a muted rehearsal](#start-a-muted-rehearsal) |

### Start on one laptop

Choose **Play on this laptop only**, paste the live link, select 720p or 1080p and set a 5–30 minute delay. Click **Start playback**. No Ethernet cable, pairing or SSH is needed. To return to a saved group, stop local playback and choose **Connect other laptops**.

### Pair once for the two-laptop event

1. **Connect** both laptops to independent internet paths. At home, try home Wi-Fi on A and a phone hotspot on B. At the venue, try the bonded router on A and tested venue Wi-Fi or a separate hotspot on B. Join the laptops by private Ethernet, directly or through a switch. Check both have addresses on the same wired IPv4 subnet.
2. **Pair** with **Host on A** and **Join as backup** on B. Check the code on both screens and choose **Trust 2 laptops** on each. For an existing three-device group, use **Forget group** on each laptop before pairing again.
3. **Optional Wi-Fi backup.** Enable it only on laptops using a different network as their primary connection. Test and save the network in system settings, reconnect to the separate routers, then [choose the adapter and saved name in the app](desktop/README.md#automatic-wi-fi-backup). Repeat after relaunching.
4. **Start from A.** For a shared start, confirm **2 connected** and paste the link on A. Choose 720p or 1080p, set the delay and click **Start playback**. A can also start alone. A late backup may miss the opening. Check its playback position before switching.
5. **Check the output**. A starts with sound. B starts muted. Move each **Hall window** to the extended HDMI display and press **F**. Only send A to the hall.

**Venue Wi-Fi is opt-in on each laptop.** After the stream starts, the app requests the saved network after about 12 seconds of detected input failure. A frozen playlist takes longer to trigger a request. The app retries after 45 seconds if the feed stays unhealthy. Both laptops could end up sharing the venue network. Check the actual connection and restore separate routers manually.

**M** toggles local sound. Closing a receiver discards its buffer. [Start a muted rehearsal](#start-a-muted-rehearsal).

<p align="center">
  <img src="docs/desktop-setup.png" width="700" alt="Primary laptop showing two connected players, a blank YouTube link field, 30-minute delay, 1080p and sound on">
</p>

## Two laptops, one hall output

```mermaid
flowchart LR
    Y[YouTube Live] -->|Home Wi-Fi or bonded router| A[Laptop A]
    Y -->|Independent hotspot or venue Wi-Fi| B[Laptop B]
    A <-->|Ethernet · timing and missing video| B
    A -->|Primary| V[Video switcher and audio mixer]
    B -->|Backup| V
    V -->|One selected source| H[Hall screens and speakers]
```

**The app recovers missing video automatically when a matching copy exists. AV switches the physical hall output manually.** The Ethernet link lets the laptops share data. The video switcher and sound mixer select what the audience sees and hears.

| What happens | What to do |
| --- | --- |
| One network drops | Stay on the current laptop while playback is healthy. The receiver can use saved video and matching copies from the other laptop. An armed receiver requests the saved venue network if its direct feed fails. |
| Both laptops lose internet | Watch the remaining buffer and prepare offline content. A full 30-minute buffer gives up to 30 minutes of playback across the group. |
| The buffer runs out | Playback pauses at the gap. Show the holding slide or approved offline video. Keep the receivers running. |
| Internet returns | The app checks YouTube DVR for matching footage and can resume in order without manual rewind. Verify the next words before returning from offline content. |
| The active laptop fails | Check the backup and switch video and sound together using the procedure below. |

### Switch from A to B

Before the event, connect each laptop to its own labelled HDMI input and audio channel. Disable duplicate HDMI sound if using a separate mixer. Rehearse the backup and the offline player.

**While A is healthy**, keep B muted in the app. Look for **B within 0.05 s of A** for at least ten seconds. This is a rehearsal target. The estimate excludes HDMI and speaker delays. B continues independently if it loses contact with A.

1. Keep B’s channel closed to the room. Click **Unmute** on B if needed. Allow about two seconds for queued audio. Preview B and check the next words on headphones.
2. If the timing matches, mute A on the mixer, select HDMI B and open only B’s audio channel.
3. If B is unavailable or out of sync, use the offline source. **Do not press Stop on A to switch laptops.** Stop ends the group session on connected peers.

The players can start at slightly different times. A seamless hardware handover is not guaranteed. A longer buffer also delays the programme by roughly the same amount. Test the actual link for replay access and the opening cue. Ads may appear. Footage missing from both receivers and YouTube history cannot be recovered.

## Start a muted rehearsal

**Two-laptop desktop** · On A, click **Sound on** before starting. Confirm that both laptops will start muted. For the fault injection tests, see [Live checks for one to three players](desktop/BUILD.md#live-checks-for-one-to-three-players).

For a full rehearsal, choose 1080p and 30 minutes. Allow the reserve to fill on both players. Disconnect A’s internet for 90 seconds while keeping Ethernet connected. Check that B receives fresh video and A keeps playing. Restore A’s connection. To simulate a primary failure, disconnect the peer cable before closing A. Confirm B continues playing. Test the physical switch separately with the AV team.

### Three-receiver command-line setup

The following steps apply only to the separate three-receiver version.

1. Connect the laptops to separate internet paths and a shared Ethernet switch. Set up the [three private SSH tunnels](continuity/THREE-PATHS.md#operator-checks).
2. On each laptop, install Python 3.12 and make `ffmpeg` and `ffprobe` available. On macOS or Linux, use the following commands to set up A.

```bash
git clone https://github.com/punsnprotons/live-stream-control-dvr.git
cd live-stream-control-dvr
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r continuity/requirements-native.txt
python continuity/link_pair.py A --trio --dvr --auto-handoff --buffer-minutes 30 --muted
```

3. Enter the live link on A. Repeat the setup on each of the other laptops, replacing `A` in the last command with `B` or `C`. Enter the same link, A’s private pairing code and its first sequence number. Use the same delay on all three.
4. Check [local status](http://127.0.0.1:8766/) on each laptop. Playback starts automatically when both peers match and the reserve fills. The browser can close. Keep the terminal and player open.

Use `--buffer-minutes 15`, `22`, or another whole number from 5 to 30. The default is 30. Allow the full delay to build before showtime.

**M** toggles sound. **F** toggles fullscreen. Verify the selected output before unmuting. See the [native playback guide](continuity/EXACT.md) for startup, recovery and rehearsal commands.

## What the live tests showed

[Independent playback tests for all three modes](docs/INDEPENDENT-TESTS.md) · [Two-laptop event plan](docs/EVENT-PAIR.md)

### Desktop v0.5.1

We introduced a 1.2-second start delay in each direction on a live 1080p YouTube stream. Both players ran muted on **one Mac** with five minutes of footage preloaded. The table shows the absolute time difference between reports for matching audio blocks.

| Trial | Initial gap | After 20 s | After 45 s | Largest gap in final 10 s before A stopped |
| --- | ---: | ---: | ---: | ---: |
| [B started behind](docs/timing-tests/behind.json) | 1,164.9 ms | 25.2 ms | 0.9 ms | 29.0 ms |
| [B started ahead](docs/timing-tests/ahead.json) | 1,181.7 ms | 27.5 ms | 16.7 ms | 34.5 ms |

B continued after simulated loss of A in both runs. **2,100 of 2,100 decoded audio blocks** matched the independent reference in order across the two players and two trials. Neither player ran out of audio. The [timing drill](desktop/BUILD.md#muted-timing-check) measures software playback. Two physical laptops, the bonded router, Windows playback and the hall audio and video switch still need rehearsal.

### Desktop v0.5.0

We ran muted 1080p YouTube Live players on one Mac with five minutes of video preloaded. We simulated network loss and Wi-Fi join requests. Each player started with no active media peers.

| Mode | Simulated outage | Result |
| --- | --- | --- |
| Solo | 5 min 25 s | Paused once and recovered 59 segments from DVR |
| **Two laptops** | 1 min 25 s | Both continued without pausing |
| **Two laptops** | 5 min 25 s | Both paused and resumed automatically. A used DVR and B used A’s copies |
| Three laptops | 1 min 25 s | All three continued without pausing |
| Late backup | A failed, then B lost internet for 63 s | B kept playing independently |

**42,200 out of 42,200 decoded audio blocks matched the reference in order** across five trials, counting each player separately. The long two-player test initially failed a check that required both players to use DVR directly. The [test report](docs/INDEPENDENT-TESTS.md) explains the corrected check against the saved results.

B started 20 seconds later in the programme in the late-join trial. Check timing on headphones before switching. Physical Wi-Fi failover, the bonding device, Windows playback and the hall AV handover still need rehearsal.

<details>
<summary>Earlier two- and three-receiver results</summary>

### Previous two-laptop desktop tests

Two muted players on **one Mac** received a real 1080p CNA YouTube Live broadcast. We simulated the network cuts and Wi-Fi join requests. Both final trials started with five minutes of video saved.

| Time offline | Playback | Matching 100 ms audio blocks across A and B | Matching video segments per player |
| --- | --- | ---: | ---: |
| 1 min 25 s | No pause | 11,700 / 11,700 | 119 / 119 |
| 5 min 25 s | Both paused and resumed automatically | 7,300 / 7,300 | 75 / 75 |

All **19,000 audio blocks** matched the independent reference in order. Two earlier trials matched the audio but failed a separate video segment check. Seven accelerated DVR tests also recovered gaps of 5 to 35 minutes. [Raw results, limitations and on-site checklist](docs/TWO-LAPTOP-TESTS.md).

**Before the event**, rehearse with the actual laptops, routers, venue Wi-Fi, HDMI switcher and speakers. The Windows build still needs a Windows rehearsal.

### Earlier three-receiver trials

These were muted 1080p tests on **one Mac** with three software receivers, prefilled buffers and an independent CNA YouTube Live reference.

**Inside the buffer.** With a 30-minute reserve and a 29-minute outage, all 36,000 audio blocks matched in order with no recorded audio underrun. One progress report exceeded the timing limit. [29-minute test details](continuity/EXACT.md#muted-rehearsal-on-one-mac)

**Beyond the buffer.** All three runs below paused and resumed automatically after reconnection.

| Reserve | Offline | Playback pause | Restart after reconnection | Matching audio blocks |
| ---: | ---: | ---: | ---: | ---: |
| 15 min | 17 min | 2 min 14 s | 14.5 s | 19,800 / 19,800 |
| 22 min | 25 min | 3 min 04 s | 5.2 s | 28,800 / 28,800 |
| 30 min | 35 min | 5 min 04 s | 5.0 s | 39,600 / 39,600 |

**88,200 consecutive 100 ms audio blocks matched the reference in order** across the three individual tests. The 15-minute run exceeded the timing limit twice. Earlier parallel runs stalled and two reference captures were incomplete. [Test method and limitations](continuity/EXACT.md#muted-tests-beyond-the-reserve)

The comparison covers decoded audio before muting. Rehearse with the event link, the actual laptops, real routers, the AV switcher and the venue sound system before use.

</details>

## Linux controller guide

**v0.2.1 · Linux release candidate**

### Features

- 720p / 1080p playback (depending on available stream variants)
- Configurable initial buffer (default 300 seconds), four parallel segment downloads
- Verified runtime recovery threshold (default 10 seconds) without reducing the target read-ahead
- Local monitoring of cache, MPV status, dropped frames, A/V sync, route and interface probe results
- Timestamp jump, suspected stall and reported missing HLS segment tracking
- Ten-minute buffer history, optional audible warnings and timestamped incident markers
- Persistent local JSONL event and CSV telemetry logs
- No VPN, external dashboard dependencies, or network configuration changes

### How it works

```mermaid
flowchart LR
  A[Authorised YouTube live stream] --> B[Streamlink]
  B -->|Media pipe| C[mpv cache and playback]
  C --> D[HDMI / audio output]
  E[Rust controller] -->|Local player IPC| C
  E -->|Supervise child process| B
  F[Linux route and interface checks] --> E
  E --> G[Local browser dashboard]
  E --> H[Local event and telemetry logs]
```

The controller uses the operating system's existing routing. A dual-WAN router or properly configured independent interfaces can help maintain connectivity, but the application does not bond links or steer individual segments. Cache duration is an estimate; missing segments can cause silent content skips or later A/V issues even when playback appears smooth.

### Quick start (Ubuntu)

See the [installation guide](docs/INSTALL.md) for prerequisites and troubleshooting. Run these commands from the project root.

```bash
sudo apt update
sudo apt install cargo rustc build-essential pipx mpv ffmpeg network-manager iproute2 iputils-ping
pipx ensurepath
export PATH="$HOME/.local/bin:$PATH"
pipx install streamlink==8.6.3

cargo test
cargo build --release
./target/release/live-stream-control
```

If Streamlink is already installed, check its version and skip the install command. Rust dependencies are downloaded during the first Cargo build. Review the version requirements in the full guide.

Open **http://127.0.0.1:8765/** in a desktop browser. Enter your authorised stream URL, select 1080p (or an offered quality), 300s startup buffer, 10s recovery and four threads. Start playback. Once playback advances, verify that the dashboard reports a verified 10s recovery threshold.

Stop via the dashboard or press Ctrl+C in the controller terminal. Stopping discards the buffered video.

### Supported platforms for the Linux controller

| Platform | v0.2.1 status |
| --- | --- |
| Ubuntu 26.04 desktop (x86-64) | Field-tested on this environment with Streamlink 8.6.3 and mpv 0.41.0 |
| Ubuntu/Debian and other Linux distros | Intended compatibility with appropriate dependencies and NetworkManager; unverified |
| Raspberry Pi 5 / ARM64 Linux | Potential source build; desktop output, decode performance and network monitoring unverified |
| macOS | Untested partial portability; Linux networking commands must be replaced for full support |
| Windows native | Not supported; Unix-only IPC/filesystem implementation must be adapted |
| WSL2 | Experimental only; GUI output and host-network telemetry not validated |

Read [Platform portability](docs/PLATFORMS.md) for implementation details. The separate Python receiver can run without the Rust controller. The native DVR rehearsal used macOS. Windows and Linux playback still need testing.

## Run the checks

From the project root, activate the Python environment above. The controller tests require Rust on a Unix host. The dashboard checks use Node.js. These commands use local test data and loopback sockets.

```bash
cargo test --locked
node tests/dashboard-smoke.cjs
python -m unittest discover -s continuity/tests
node continuity/tests/programme.cjs
node continuity/tests/dvr_preview.cjs
node continuity/tests/countdown.cjs
```

For the desktop suite, use the [packaged Mac runtime](desktop/BUILD.md#automated-checks) to test wired discovery, trust, peer transfer and the player interface. The command-line environment alone lacks the desktop UI dependencies.

For a real stream, follow the [muted outage drills](continuity/EXACT.md#muted-tests-beyond-the-reserve). The drills can transfer several gigabytes. Run one case at a time.

## Documentation

- [Install, operate and troubleshoot](docs/INSTALL.md)
- [Detailed operation and diagnostic reference](docs/OPERATIONS.md)
- [Platform portability roadmap](docs/PLATFORMS.md)
- [Acceptance and rehearsal checklist](docs/TESTING.md)
- [Release notes](CHANGELOG.md)
- [Privacy and security](SECURITY.md)

## Linux field test and limitations

Field tests of v0.2.1 on Ubuntu have demonstrated continued playback through simulated route outages and timestamp jumps, including a 101-second observed route outage followed by 15 reported missing segments. No detected playback stalls occurred in that test. This does not establish uninterrupted content delivery: a large media timestamp jump and temporary A/V deviation were also observed. Testing conditions differ, and full-event endurance and on-site tests remain necessary.

Keep an independently tested fallback receiver. Do not use this solution for safety-critical communications. Only use streams you are authorised to receive and display.

## Credits and use

Malik created the original Live Stream Control Centre, including the Rust controller, Streamlink and mpv integration, operator dashboard and diagnostics. This edition adds the desktop app, independent playback on one to three receivers, automatic DVR recovery and outage tests.

The source is published with permission. No open-source licence is granted by this repository. Contact the respective authors for permission to reuse or redistribute their work. Third-party dependencies retain their own licences.
