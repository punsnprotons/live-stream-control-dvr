# Installation and operation

## 1. Requirements

- Ubuntu desktop 26.04 (tested); a user account with a graphical session and permission to install packages
- A display and audio output appropriate for the venue
- A stable internet connection; two independent connections are recommended for event use
- Rust/Cargo, a native build toolchain, Python/pipx, Streamlink, mpv, FFmpeg
- NetworkManager, iproute2 and iputils-ping for network monitoring
- A modern web browser on the same machine

Tested dependency versions: Streamlink 8.6.3, mpv 0.41.0, FFmpeg 8.0.1. Other versions must be validated. Node.js is optional for the dashboard smoke test; no Node runtime is needed to operate the controller.

## 2. Install dependencies

```bash
sudo apt update
sudo apt install cargo rustc build-essential pipx mpv ffmpeg network-manager iproute2 iputils-ping git
pipx ensurepath
export PATH="$HOME/.local/bin:$PATH"
```

If Streamlink is absent:

```bash
pipx install streamlink==8.6.3
```

If it is already installed, inspect the version rather than replacing a working installation.

```bash
rustc --version
cargo --version
streamlink --version
mpv --version | head -n 1
ffmpeg -version | head -n 1
nmcli --version
```

If the packaged Rust version is too old for dependencies, use the official Rust toolchain installer at https://rustup.rs/ after reviewing its instructions. On a non-Ubuntu system adapt the package names to that distribution.

## 3. Obtain the source

Clone the public repository.

```bash
git clone https://github.com/punsnprotons/live-stream-control-dvr.git
cd live-stream-control-dvr
```

Alternatively, extract the source ZIP and change directory to the folder containing Cargo.toml.

## 4. Build and verify

Run as your ordinary desktop user, not sudo:

```bash
cargo test
cargo build --release
```

Optional browser dashboard smoke test if Node.js is installed:

```bash
node tests/dashboard-smoke.cjs
```

The initial build needs internet access to download crate dependencies. The first successful build generates Cargo.lock if absent; keep a copy for repeatable future builds. Record exact dependency versions during rehearsal.

## 5. Launch

From the project directory:

```bash
./target/release/live-stream-control
```

Open http://127.0.0.1:8765/ in a browser. Do not expose the port to other machines. Enter an authorised live URL and choose an available quality. Recommended test defaults: 1080p, 300-second initial buffer, 10-second recovery, four threads. Wait for initial buffering; confirm MPV displays video and audio, and the dashboard verifies the 10-second recovery threshold.

Playback settings are intentionally conservative. Legacy mode retains the original startup threshold during recovery. A 5-second threshold is experimental, not the recommended event setting.

Use MPV's normal window placement and fullscreen controls. If selecting a display by name is not supported by the compositor, move the MPV window to the hall output, then press f. Keep the dashboard on the operator display. Audio warnings are opt-in; keep them disabled if browser audio feeds the venue PA.

## 6. Daily operation and shutdown

Start with both independent connections available; validate each route separately before the event. The application monitors but does not modify system routes.

Stop via the dashboard or Ctrl+C in the terminal. This stops Streamlink and mpv and discards the playback reserve. Keep the earlier working executable and an independent Chrome playback fallback. Never run two controller versions on the same port.

Local diagnostics persist in `~/.local/state/live-stream-control/sessions/` (or under XDG_STATE_HOME). Export the full events and telemetry CSV from the dashboard for analysis. Review/redact before sharing.

## 7. Troubleshooting

| Symptom | Check |
| --- | --- |
| streamlink not found | `pipx list`; `export PATH="$HOME/.local/bin:$PATH"`; `streamlink --version` |
| Build fails | Check the Rust toolchain, native compiler and network access to crate registry. Share the specific errors. |
| Port 8765 in use | Stop the existing controller first; do not start both versions. |
| URL rejected / no streams | Check the authorised stream URL and run `streamlink "YOUR_AUTHORISED_URL"` (listing only). |
| YouTube sign-in / bot challenge | Check whether the same connection works in the official browser player; avoid relying on a VPN exit with blocked IP reputation. Use the official player fallback, not attempts to bypass access controls. |
| Playback does not start | Check Streamlink and MPV status, buffer duration, and selected quality. Startup may take several minutes. |
| Recovery threshold unverified | Inspect the MPV property readback and logs; restart in Legacy mode if appropriate, then test. |
| No network data | Check `nmcli device status`, `ip -4 route get 1.1.1.1` and whether interface-bound ICMP is permitted. |
| Missing segments | Preserve logs. Cache duration does not guarantee continuous content. Maintain independent connectivity; watch for delayed timestamp jumps. |
| No video or sound on venue display | Check MPV window placement, HDMI output and audio device; independently test display and PA. |

## Official component documentation

- Streamlink: https://streamlink.github.io/install.html
- mpv: https://mpv.io/manual/stable/
- Rust: https://www.rust-lang.org/tools/install
