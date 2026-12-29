# Platform portability

v0.2.1 is the Linux-tested source release. Rust itself, Streamlink and mpv are cross-platform, but this controller has platform-specific integration.

## macOS (candidate for a future port)

- Unix-domain sockets and Unix file permissions are available, so much of the existing controller and mpv IPC can be reused.
- Replace Linux `nmcli`, `ip -4 route get` and the Linux interface-bound ping syntax with a macOS backend, using appropriate native route/interface APIs or tools.
- Resolve Homebrew/pipx executable paths, GUI display names, audio output, user state directory and subprocess shutdown.
- Test secure local IPC, Apple Silicon builds, network failover, and physical HDMI output.
- Do not describe stock v0.2.1 as a supported native macOS application.

## Windows (requires a port)

- Replace `std::os::unix` imports, UnixListener/UnixStream, and Unix permission extensions. mpv uses Windows named pipes for IPC; use a restricted local pipe with timeouts.
- Use a cross-platform secure random source rather than `/dev/urandom`; use Windows user-local app-data paths and appropriate ACLs.
- Replace network diagnostics with a Windows adapter/route backend and suitable interface-specific probes.
- Discover Streamlink and mpv executables on PATH, test inherited media pipe and child process shutdown, then validate Windows display/audio behaviour.
- WSL2 may run Linux binaries, but Windows host routing and GUI output differ, so it is not a production recommendation.

## ARM64 Linux / Raspberry Pi 5

The project has no deliberate x86-specific code. Build from source on the target ARM64 Linux desktop; verify Rust crate availability, mpv's decoder and hardware acceleration, NetworkManager and the video/audio display chain. Start with 720p then verify 1080p for the full event duration. Not currently field-tested.

## Proposed roadmap

Keep v0.2.1 unchanged as the event baseline. Develop platform interfaces for player IPC, network measurement, local storage/randomness and process supervision in a separate branch. Add automated compilation and mocked IPC tests for Linux, macOS and Windows; then conduct real playback and disconnect/reconnect tests on each operating system. Supply platform binaries only after successful build and validation.

Reference: https://mpv.io/manual/stable/#json-ipc
