# Build and test the desktop

Operators should use the [desktop guide](README.md). These commands are for development on an Apple silicon Mac with Xcode command-line tools, Python 3.12 and uv. Use empty staging and output folders. The build includes Python, Qt, SDL, Streamlink, PyAV and standalone FFmpeg tools. It downloads several hundred megabytes and requires several GB of temporary disk space.

From the repository root on macOS, run the following.

```bash
set -e
work=$(mktemp -d)
out=$(mktemp -d)
uv pip install --target "$work/tools" uv==0.14.0 ziglang==0.14.1
u="$work/tools/bin/uv"
"$u" python install --no-bin -i "$work/runtimes" cpython-3.12.16-macos-aarch64-none cpython-3.12.16-windows-x86_64-none
py="$work/runtimes/cpython-3.12.16-macos-aarch64-none/bin/python3"
"$u" pip install --python "$py" --only-binary :all: --target "$work/mac" -r desktop/requirements.txt
"$u" pip install --python "$py" --python-platform x86_64-pc-windows-msvc --only-binary :all: --target "$work/win" -r desktop/requirements.txt
QT_QPA_PLATFORM=offscreen PYTHONPATH="$work/mac" "$py" desktop/icons.py "$work"
iconutil -c icns "$work/Control.iconset" -o "$work/Control.icns"
"$py" desktop/package.py "$work" "$out" both
ls -lah "$out"
```

The Mac launcher is ad hoc signed. The Windows GUI launcher is cross-compiled for x64. Neither package has a publisher certificate. Keep binaries for local rehearsal until platform distribution and dependency licence requirements have been reviewed.

## Automated checks

```bash
res="$out/Live Stream Control.app/Contents/Resources"
LSC_MEDIA="$res/media" "$res/runtime/bin/python3.12" -EsB -m unittest discover -s desktop/tests
```

These tests exercise local discovery on test ports, persisted trust after changing ports, refusal of untrusted or stale peers, peer media transfer and GUI states. Use a clean group of two actual laptops to check real UDP broadcast, OS permissions, Ethernet reconnects, AV timing and Windows playback.

## Legacy three-device check with a dummy audio device

Run only when authorised to receive CNA YouTube Live. This starts three offscreen windows and native players with separate temporary identities on one Mac, uses a five-minute delay and consumes network bandwidth. It verifies all three previews, the primary sound-on default, muted backups, the primary mute toggle and group stop. SDL sends the audio to a dummy device. The test does not verify speakers or HDMI. No system network settings change. The script stores UI screenshots in the supplied directory.

```bash
check="$PWD/desktop/live_check.py"
(cd "$res" && runtime/bin/python3.12 -EsB -u "$check" "$work/check")
```

## Two-player live checks

From the repository root, set `res` as above and supply an authorised, active 1080p YouTube Live link in `url`. These opt-in tests consume bandwidth and need accessible five-second MPEG-TS segments with matching DVR history. The accelerated check needs about an hour of history and downloads two copies. Use a test broadcast, never an active hall session.

```bash
py="$res/runtime/bin/python3.12"
export LSC_MEDIA="$res/media"
export SSL_CERT_FILE=$("$py" -EsB -c 'import certifi;print(certifi.where())')
"$py" -EsB desktop/pair_rehearsal.py "$url" "$work/fill.json"
"$py" -EsB desktop/pair_rehearsal.py "$url" "$work/playing.json" --prefill
"$py" -EsB desktop/pair_rehearsal.py "$url" "$work/exhaust.json" --exhaust
"$py" -EsB continuity/tests/duo_history.py "$url" "$work/history.json"
```

The paired rehearsal runs two native players with mute enabled and dummy audio output. It uses isolated loopback ports and replaces the Wi-Fi join function with a test double. Both ordinary and prefilled trials deny live playlist reads separately, together for 85 seconds, then briefly twice. The exhaust trial preloads five minutes and blocks both inputs for 325 seconds. Expect a pause followed by automatic recovery. Historical tests compare seven overlapping recovered timelines with an uninterrupted reference. See the [evidence and field checklist](../docs/TWO-LAPTOP-TESTS.md).
