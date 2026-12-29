# Live Stream Control Centre

Play an authorised YouTube Live broadcast in an event hall with a deliberate delay. If internet access drops, the audience keeps watching from the local reserve.

Built on **Malik’s Live Stream Control Centre**. His Rust controller manages Streamlink and mpv. The optional three-laptop receiver adds a longer reserve and automatic recovery from compatible YouTube DVR history.

[Desktop app](desktop/README.md) · [Terminal setup](#start-a-muted-rehearsal) · [Test results](#what-the-live-tests-showed) · [Linux guide](#linux-controller-guide) · [Run the checks](#run-the-checks)

| Choose a mode | Startup reserve | Playback | Setup |
| --- | --- | --- | --- |
| **Linux controller** · default | 5 minutes by default | mpv with a local dashboard | [Ubuntu quick start](#quick-start-ubuntu) |
| **Three receivers** · rehearsal | 5–30 minutes | Native player with automatic gap recovery | [Pair the laptops](continuity/THREE-PATHS.md) · [Start playback](#start-a-muted-rehearsal) |

## Three laptops, one hall output

```mermaid
flowchart LR
    Y[YouTube Live] -->|Singtel 5G| A[Laptop A]
    Y -->|5G router 2| B[Laptop B]
    Y -->|Venue Wi-Fi| C[Laptop C]
    A <--> S[Private Ethernet switch]
    B <--> S
    C <--> S
    A -->|HDMI and audio| H[Hall]
```

Use three laptops, a switch with at least three available ports and three Ethernet cables. Each laptop uses its own internet connection. The wired network lets them compare and share verified segments. **Only A feeds the hall.** Keep B and C ready as backups. Switching the hall to another laptop is manual.

| What happens | What the audience sees |
| --- | --- |
| One connection fails | Playback can continue using local or peer copies. |
| All three fail | The countdown shows how much continuous playback remains. |
| The reserve runs out | Playback pauses at the gap. |
| Internet returns | If DVR still has matching footage, the same player resumes in order without a manual rewind. |

> **Before relying on recovery** · Test the actual broadcast link. Missing or incompatible history can leave playback paused. Ads may appear. A 30-minute reserve also delays the programme by roughly 30 minutes.

## Desktop rehearsal

Open the [desktop app](desktop/README.md) on each wired laptop. Choose **Host on A** on the primary. Compare and approve the same group code once on all three. The app remembers the group. Paste the link on A, select the reserve and click **Start playback**. Video plays inside each local app. A starts with sound through its selected system output. B and C start muted to avoid echo. For a silent rehearsal, click **Sound on** on A before starting. This mode handles discovery, pairing and media transfer without SSH or terminal commands.

## Start a muted rehearsal

The commands below are for the separate command-line version.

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

We blocked all three software inputs on one Mac while a separate reader followed CNA YouTube Live at 1080p. Each muted run started with a reserve from DVR. All three resumed automatically after the reserve ran out.

| Reserve | Offline | Playback pause | Restart after reconnection | Matching audio blocks |
| ---: | ---: | ---: | ---: | ---: |
| 15 min | 17 min | 2 min 14 s | 14.5 s | 19,800 / 19,800 |
| 22 min | 25 min | 3 min 04 s | 5.2 s | 28,800 / 28,800 |
| 30 min | 35 min | 5 min 04 s | 5.0 s | 39,600 / 39,600 |

**88,200 consecutive 100 ms audio blocks matched the reference in order** across the three individual tests. The 15-minute run exceeded the timing limit twice. Earlier parallel runs stalled and two reference captures were incomplete. [Test method and limitations](continuity/EXACT.md#muted-tests-beyond-the-reserve)

The comparison covers decoded audio before muting. Rehearse with the event link, three physical laptops, real routers, the AV switcher and the venue sound system before use.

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

Malik created the original Live Stream Control Centre, including the Rust controller, Streamlink and mpv integration, operator dashboard and diagnostics. This edition adds the optional three-receiver playback mode, automatic DVR recovery and outage tests.

The source is published with permission. No open-source licence is granted by this repository. Contact the respective authors for permission to reuse or redistribute their work. Third-party dependencies retain their own licences.
