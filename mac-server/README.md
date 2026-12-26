# HomeAudioSync Mac Server 0.5.0 — Native
Independent local web remote for macOS Music. No Airfoil, paid developer membership, or third-party Python packages required. Python 3 is required.

## Installation
1. Download the repository ZIP from Code → Download ZIP. Extract it and open Terminal. Type `cd ` (with space), drag the extracted mac-server folder into Terminal, then press Return.
2. Launch Music and pair the Marshall with the Mac in System Settings → Bluetooth. Both HomePods must be on the same home network.
3. Run `python3 server.py` and open http://127.0.0.1:8765 on the Mac. Enter the key printed in Terminal. Allow macOS Automation access to Music if asked.
4. Choose the HomePods in the web interface. The device list reflects Music's AppleScript route list, not acoustic confirmation. Check whether Marshall appears and can be selected in parallel.
5. If not, investigate Audio MIDI Setup → Window → Show Audio Devices → + → Create Multi-Output Device. Connect the AirPlay devices first where available. If macOS permits combining the desired outputs, select the combined device as system output and select the computer route in Music. This is a manual experiment, not a guaranteed solution. Check physical playback on all three devices.
6. Press Gerätebericht laden to inspect native macOS audio devices. Report failures with the exact error; do not share the access key.
7. For iPhone remote access stop the server with Ctrl+C, look up the Mac's private IPv4 address under System Settings → Network → Details → TCP/IP, then run `python3 server.py --bind YOUR_MAC_IPV4` (replace the placeholder). Open the printed address in Safari on the same trusted Wi-Fi; enter the new key and add to Home Screen if offered. No GitHub Pages required for the remote.
8. Keep the Mac awake while playing. Stop the server with Ctrl+C.

## Status
Implemented: native Music transport, master volume, Music route list/selection, system_profiler audio report, access-key-protected local HTTP remote.
Not implemented: independent PCM distribution, separate Bluetooth delay, automatic calibration, continuous drift correction, catalog search, automated startup. No guarantee that the three devices are simultaneously accessible. Apple Music playback stays in Apple's Music app; no DRM bypass. Native AppleScript calls and actual output are not yet tested on macOS. Local HTTP is unencrypted: trusted home LAN only, no port forwarding.
