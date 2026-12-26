# HomeAudioSync Mac Server 0.4.0
No Apple developer membership required. This is a local HTTP remote for the Music app and Airfoil (separate third-party commercial license). Airfoil handles real audio distribution, buffering and sync. No independent audio engine or automatic calibration is implemented. AppleScript and physical playback are not yet tested on macOS.

## Start
1. Download the repository ZIP from GitHub Code → Download ZIP and extract it. Open Terminal; type `cd ` then drag the extracted mac-server folder into Terminal and press Return.
2. Check `python3 --version`; Python 3 is needed (install if absent). Launch Music and Airfoil. Pair Marshall with the Mac; confirm both HomePods appear in Airfoil.
3. Find the Mac's private IPv4 address in System Settings → Network → active connection → Details → TCP/IP.
4. Run `python3 server.py --bind YOUR_MAC_IPV4` (replace YOUR_MAC_IPV4 with the address). Keep the Terminal running and allow incoming connection if macOS asks. Approve Automation access to Music/Airfoil if prompted.
5. On the iPhone, on the same trusted Wi-Fi, open the HTTP address printed in Terminal in Safari and enter the printed access key. Set Music as Airfoil source, connect the three speakers (not the iPhone), then play the chosen music. Use Airfoil Advanced Speaker Options if needed. Add the page to the Home Screen if Safari offers it.
6. Stop with Ctrl+C. A restart generates a new access key. Keep Mac awake while playing; display can sleep.

## Security / limits
Local HTTP only: the access key travels unencrypted; no Internet port forwarding; trusted private LAN only. GitHub Pages cannot reliably call a local HTTP API from HTTPS; use the local server URL instead. This is not a service worker PWA. No Apple Music catalog search in this remote; choose music on Mac or use Apple's own remote options. No automatic startup yet. No runtime or end-to-end testing on Mac/iPhone. If scripting fails, inspect the installed Airfoil scripting dictionary and grant appropriate Automation permissions. 
