# Samsung TV installation

Request: "Can you replace the YouTube app on the samsung TV on the wifi network with this same app, or a new app with the same restrictions?"

Current focus: identify the Samsung TV and determine whether developer installation is available. Preserve the existing TV apps and settings until a restricted replacement is installed and verified.

1. Discover the TV using Samsung HTTP discovery, SSDP, and the Tizen developer port. Primary command: `node .temp/samsung-tv/discover.mjs`. Next: 2. If no TV responds, record reachability and the exact prerequisite in this file.
2. Inspect the TV model, OS, and developer access. Reuse the account-library rules in `x.js`; signed-out playback must remain blocked. Next: 3. If developer access is unavailable, record the required TV-side step and do not remove YouTube.
3. If installation is supported, produce a compatible restricted app, add behavior tests before implementation, run relevant existing tests, and install and check it on the identified TV. Next: 4. If no safe compatible route exists, record the reason and supported alternative.
4. Review the result, save commands and results, and report installed versus unverified behavior accurately. Commit and push product changes only if any are made.

The environment supplies no SQL task graph. No product changes or TV mutations have been made.
