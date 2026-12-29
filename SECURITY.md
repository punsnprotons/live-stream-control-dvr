# Security and privacy

The controller binds HTTP only to 127.0.0.1:8765 and uses a random local API token. mpv IPC uses a per-session Unix socket in a private temporary directory. Never expose either endpoint across a network or use an insecure reverse proxy. Run unprivileged in the actual graphical session.

The optional three-receiver mode uses a local status page on port 8766 and peer ports 8781–8783. Keep these bound to loopback. Use the [private wired tunnel setup](continuity/THREE-PATHS.md#operator-checks) with trusted hosts. Treat pairing codes and stream links as private. Avoid including them in screenshots or issues.

Event and telemetry logs may include URL fragments, time information, device/interface names and incident notes. Although the controller attempts to redact URL-shaped tokens, review logs before sharing. Never commit telemetry, event logs, credentials, signed stream URLs or machine-specific configuration to the repository. No personal test logs are included.

Report security issues privately to the repository owner rather than posting sensitive diagnostics in an issue.

## Desktop receiver

The desktop uses UDP discovery and mutually authenticated TLS on port 48542 on a dedicated wired network. Its discovery listener checks the selected subnet. Compare the group code on every paired laptop before first approval. Keep the local device identity private and forget the group on remaining laptops when replacing a device. The desktop operates independently of the command-line SSH and loopback setup.

The optional venue fallback asks macOS or Windows to join a previously tested Wi-Fi network. Only enter a trusted saved network name on each laptop. The app keeps this value in memory and does not send it to peers. Check venue login requirements and confirm Wi-Fi access locally before the event.
