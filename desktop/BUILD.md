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

These tests exercise local discovery on test ports, persisted trust after changing ports, refusal of untrusted or stale peers, peer media transfer and GUI states. Use a clean group of three actual laptops to check real UDP broadcast, OS permissions, Ethernet reconnects, AV timing and Windows playback.

## Optional live check with a dummy audio device

Run only when authorised to receive CNA YouTube Live. This starts three offscreen windows and native players with separate temporary identities on one Mac, uses a five-minute delay and consumes network bandwidth. It verifies all three previews, the primary sound-on default, muted backups, the primary mute toggle and group stop. SDL sends the audio to a dummy device. The test does not verify speakers or HDMI. No system network settings change. The script stores UI screenshots in the supplied directory.

```bash
check="$PWD/desktop/live_check.py"
(cd "$res" && runtime/bin/python3.12 -EsB -u "$check" "$work/check")
```
