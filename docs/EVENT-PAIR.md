# Two-laptop event plan

**Use A and B only.** Connect them with one direct Ethernet cable for sharing. A small isolated switch is an alternative if direct Ethernet does not work. No SSH or third receiver is required.

| Connection | A · Hall feed | B · Backup |
| --- | --- | --- |
| Internet | First router or tested bonded device | Independent router or venue Wi-Fi |
| Private data | Ethernet to B | Ethernet to A |
| Picture | HDMI input A | HDMI input B |
| Sound | Mixer channel A open on cue | Channel B closed until checked |
| App | Host on A | Join as backup |

If a bonded device uses both mobile networks, keep B on venue Wi-Fi or another separate connection. Verify which connections the device actually uses. Avoid connecting its router LAN to the private peer cable. If the device uses an Ethernet port for internet, A may need a second wired adapter. Select the private link in app settings. A venue Wi-Fi join request may not change the default route if the OS still favours wired internet.

## Before opening the hall

1. **Power and network.** Connect chargers and disable sleep. Confirm separate internet access, working IPv4 on the private cable and local network permission. Test the Wi-Fi login on both laptops. Only enable the [optional Wi-Fi backup](../desktop/README.md#automatic-wi-fi-backup) after testing reconnection. Leave it off on a laptop using venue Wi-Fi as its normal input.
2. **Pair once.** Choose Host on A and Join as backup on B. Compare the code and click Trust 2 laptops on both. Confirm **2 connected**. If Ethernet is unavailable, choose **Play on this laptop only** and paste the link on each machine. In solo mode there is no peer sharing. Mute B before starting.
3. **Receive the link.** Confirm the stream is live and authorised, check replay availability and clarify ads. On A choose 1080p and the approved delay of 5–30 minutes. Click Start playback. Confirm the correct programme and growing reserve on both screens. Each player starts when its own buffer is ready. Keep the venue feed closed until the operator’s cue.
4. **Verify picture and sound.** Move both Hall windows to the extended displays. Press F. Check all screens and listen privately to each mixer input. Disable duplicate HDMI audio when using separate sound leads. Keep only A going to the room. Mute B again in the app so it can adjust its timing. Look for [B within 0.05 s of A](../desktop/README.md#backup-timing) for ten seconds before the handover drill.
5. **Prepare offline material.** Load the holding slide, announcement and approved videos from Comms on the venue’s offline source. Rehearse the changeover with the AV operator. Confirm backup power and a spoken announcement if sound or projection fails.

## During the programme

| Event | Action |
| --- | --- |
| Internet or Ethernet drops, A still plays | Stay on A. Monitor reserves and recovery. Keep both players open. |
| A fails | Keep B closed on the mixer. Unmute B in the app and use headphones to check the next words. If aligned, mute A on the mixer, select HDMI B and open B’s channel. **Do not press Stop on A to switch.** |
| B joined late or timing is uncertain | Use the holding source. A late start can miss the opening. Each player has its own clock. Blind switching can skip or repeat words. |
| Both reserves run out | Show the holding slide and play approved offline material. Leave the apps running. Check recovered video and sound before returning to the hall. If matching footage is unavailable, do not assume the gap can be repaired. |
| Programme ends | Wait for the last delayed words. Stop playback and verify both receivers have stopped. |

Before showtime, repeat the full test with the event laptops, router failures, Ethernet unplugged, the actual HDMI switcher and the hall speakers. Recovery in a muted software test cannot certify physical handover.
