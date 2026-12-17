# Native TV playlist entry and playback matrix

This supplement validates physical-device evidence. The fixture test is not a TV run and is not a release qualification.

## Identify the starting surface before pressing Play

| Family | Name the separate UI path when it exists |
| --- | --- |
| Home | Playlist shelf card; a direct Play action; resume with a retained list; topic, music, or Mix entry. |
| Search | Playlist tile; direct Play; Search reached from Watch; a separately exposed voice/filter route. A result that is only a video is not a playlist entry. |
| Library | Owned playlist and saved playlist; Liked Videos and Watch Later when the current profile exposes each as an actual playable list. |
| Subscriptions and channels | Subscriptions feed card; subscribed channel Playlists tab; featured playlist, general Playlists tab, and **Play Mix** from a channel's For You shelf where offered. Do not treat a normal channel video as a list. |
| Watch | Explicit playlist-panel row (including later rows); playlist recommendation; actual playlist end-screen card. |
| Other | Exact playlist deep link; paired-device play of an actual playlist; a native Mix page. Individual cast items collected into a transient queue are a different feature. |

[YouTube's TV app guide](https://support.google.com/youtube/answer/7583931?hl=en) documents search, Home, Subscriptions, the TV Library, and the second-device queue. [TeamYouTube's TV update](https://support.google.com/youtube/thread/279838058/q2-24-quarterly-update-latest-improvements-made-to-the-experience-for-youtube-on-tv?hl=en) describes the channel For You **Play Mix** entry distinctly. These sources establish that the path can exist, not that a specific signed profile and renderer currently expose it. For example, [YouTube's search filter help](https://support.google.com/youtube/answer/111997) is desktop help and is not TV evidence. The installed application, signed profile, actual focus/activation, and visible playlist identity have the last word.

“Not offered in this observed view” is not “not possible”. Record the account context generically, keep positive evidence from other views, and leave every unobserved route explicitly unmeasured. Do not change saved lists, account settings or phone policy to manufacture a coverage claim.

## Prove movement in each observable path

Use the same already eligible playlist on multiple paths where available and one short eligible alternative when a family does not expose it. Begin with default Play at the first eligible native row; explicit row or resume must honor the observed occurrence instead. Record the actual app/player pins and list ID. Require two increasing readings on an actual attached media source, not only focus, renderer text, or hash navigation.

For every real entry path run:
1. **Ordinary Play:** prove activation and playing identity; observe an actual natural end and a separate real Next, both honoring native order.
2. **Shuffle at start:** prove actual Shuffle launch from that originating path, snapshot the expected shuffled next first, then verify actual end and Next materially change media to those predicted items.
3. **Toggle while playing:** physically focus/use the native Shuffle action. Observe mode ON and OFF, each on the same active source without seeking, restart or interruption. Show that Next uses the independently recorded shuffle and native order respectively. Keep manual Next and natural-end evidence separate.

An exact title/ID can occur twice. When it does, the clip ID alone does not identify the selected row: record the independently visible native position, and distinguish repeated media that actually begins moving from a frozen or reloaded title. In the fixed list proof keep the original positions of excluded rows; never guess the platform index from a filtered/deduplicated list. For dynamic Mixes, qualify only the observed next transition from a fresh bounded native order view; do not extrapolate a fixed whole-list order. Treat a native repeat setting, an exhausted shuffled queue and normal autoplay recommendations as separate tests. [YouTube documents separate TV repeat modes](https://support.google.com/youtube/answer/10788593?hl=en-GB0).

Run the evidence fixtures with:

```shell
node tools/tizentube_native_playlist_entry_matrix_test.js
```

`checkEntry` verifies only the distinct native entry and active occurrence (including a genuine shuffle-start receipt if supplied). `checkOrderedNext` adds one attributable ordinary Next or natural-end transition. `summarizeInventory` deliberately does not mark hardware coverage complete. Use the existing shuffle, toggle and terminal receipts for the remaining portions of the matrix.
