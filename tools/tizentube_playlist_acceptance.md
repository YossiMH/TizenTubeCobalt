# Playlist playback acceptance on Android TV

Run the no-network playback contract with:

    node tools/tizentube_playlist_playback_test.js

This covers native playlist identity at shuffle start and after a video ends, the native PLAYER_PLAY_NEXT signal, the player-actions renderer and shuffle toggle without restarting the clip, queue exhaustion, and scope/race checks. It deliberately does not claim that the installed TV version renders the action or that its physical Next control reaches the expected dispatcher. Compare the transport and engagement-action shapes with upstream TizenTube's mods/ui/customUI.js before adapting another TV build.

## Optional real browser/media fixture

This harness uses a fresh headless Chromium/Edge profile, a loopback-only server, actual keyboard activation and media playback, and test renderer/navigation shapes. It exercises seven named fixture entry contexts with a common modeled playlist-details dispatcher in three modes. It is not evidence that an actual Android TV contains these surfaces. It deliberately expects the baseline to exhibit the previous missing list context and missing player control.

Generate a small, rights-free local video with FFmpeg:

    ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=s=160x90:r=12 -an -t 4 -c:v libvpx-vp9 -threads 1 clip.webm

Save an exact pre-change player script and the candidate script, choose an existing Chromium executable, then run:

    node tools/tizentube_playlist_browser_test.cjs baseline.js candidate.js clip.webm CHROMIUM_PATH PRIVATE_SCRATCH

To isolate a double-advance regression, add `--retired-media-only`: start one video, advance manually to a new visible video, and let the retired video element emit its own real `ended` after the next route is playing. The event must not skip the new video or dispatch again. A second case advances twice, then lets two actual retired media elements independently finish while a third is playing. Neither may hand off to native autoplay. Use `--late-playing-only` to isolate a different race: the next route is acknowledged before its source loads, the old visible media plays again and genuinely ends, and only the actually loaded successor may advance. Use `--toggle-gap-only` to separately start normally, send real native Next, and turn on Shuffle during the old-to-new source transition. Delayed events from the known former source must not skip the selected clip. The normal toggle checks also require zero actual seek events in both directions.

The scratch directory must already exist. The JSON receipt reports a genuine old-code red and each successful browser-fixture case. No YouTube credentials, access, physical TV, audio output, opening an interactive browser, third-party machine, or automated deployment is required.
## Distinguish the real TV renderer and natural playback path

A mounted Cobalt player can expose `YTLR-PLAYER-ACTIONS-CONTAINER.__instance` without exporting its constructor from the global registry. The verified live renderer had a native `command` field and an instance engagement-action getter; the portable regression mirrors that exact public app shape. Natural playback must prefer the shuffled member even when the TV normally routes straight to the adjacent ordered clip. Separate direct video events, terminal `timeupdate`, and arbitrary deliberate row navigation. An application route changing before a directly observed media end is not evidence of a successful natural advance. At the end of a shuffle queue, test both natural completion and physical Next: return to the actual list once, and do not let the old element's later ended event autoplay into a new video. A different media source or a real seek/restart on the same element must still use the new generation normally.

## Physical run matrix

Find each route in the TV UI. If it feeds the same playlist details page, record that convergence but still prove the entry arrives at that exact list. Do not count a deep link used for setup as a successful search, Home, Library, or channel navigation.

| Entry surface | Native evidence to capture |
| --- | --- |
| Home playlist shelf and any playlist quick action | Tile/video distinction, browsing vs direct start command |
| Search | Playlist result and overflow actions; distinguish a search-result video from a whole playlist |
| You / Library: saved playlists and your own playlists | Saved card, exact stable list context and continuation, no new access |
| You / Library: Liked videos or Watch later, if present | Built-in list identity, normal start, eligibility and continuation |
| Subscriptions: channel shelf and channel's Playlists tab, if shown | Originating guide/channel command and resulting playlist route |
| Watch page: playlist card, Up Next playlist panel and its overflow | Distinguish an in-list selection from related video/recommendation navigation |
| Other actual entry surface discovered, such as a channel shelf, saved recommendation or supported TV deep link | Name the real origin and verify distinct command routing; exclude generated Mixes unless actually tested |

For each reachable surface, record these behaviors separately:

1. Start the list normally. Independently know the current approved members and their original sequence. Let the first sampled video reach its normal ending and prove the next eligible video really renders and advances. Where exposed, separately press the player's **Next** and verify the different successor is still from the exact list.
2. Start from the visible **Shuffle** control. Check actual position/video/playlist evidence, the effective shuffle sequence (not just a highlighted icon), natural progression after ending, and the physical Next control where available. Require multiple verified members and no repeats for a deterministic short fixture; a single out-of-order playback is not a full queue test.
3. Turn Shuffle on while playing. This must not seek, restart, leave the list, replace the current clip or silently re-enter browse. The next actual transition should follow the shuffled queue. Turn it off while playing and preserve the present clip again; subsequent Next follows the real eligible native sequence from that clip. Do not infer playback from an accepted dispatch, nonempty queue, player poster or route hash alone.
4. Exercise natural end, manual Next, and skip/return/account changes as separate stimuli. Keep the whitelist, morning-startup hold and school reminder controls intact. A public playlist by itself does not authorize a video.

A physical pass needs exact APK/script revision, observed entry source and control, exact playlist ownership match and verified current/successor video identity, and at least two advancing media positions for each accepted playback observation. A route not present in the tested account/region is not a pass; record what was accessible and the remaining coverage. Do not publish signed-in account data, private watch history or hardware logs in this repository.
