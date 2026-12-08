from pathlib import Path
p=Path("tools/tizentube_allowed_only_test.js")
s=p.read_text(encoding="utf-8")
marker="console.log('All TizenTube allowed-only unit tests passed.');"
ins="\nconst morningProgressFixture = {\n  contents: { sectionListRenderer: { contents: [\n    { tileRenderer: {\n      contentType: 'TILE_CONTENT_TYPE_VIDEO',\n      contentId: 'progress-one',\n      onSelectCommand: { watchEndpoint: { videoId: 'progress-one' } },\n      header: { tileHeaderRenderer: { thumbnailOverlays: [\n        { thumbnailOverlayResumePlaybackRenderer: { percentDurationWatched: 73 } }\n      ] } }\n    } },\n    { tileRenderer: {\n      contentType: 'TILE_CONTENT_TYPE_VIDEO',\n      contentId: 'progress-two',\n      onSelectCommand: { watchEndpoint: { videoId: 'progress-two' } },\n      header: { tileHeaderRenderer: { thumbnailOverlays: [] } }\n    } }\n  ] } }\n};\nassert.deepStrictEqual(mod.collectMorningProgress(morningProgressFixture, {}), {\n  'progress-one': 73,\n  'progress-two': 0\n}, 'morning progress collector must preserve resume percentage and treat no resume overlay as unplayed');\n\n"
if marker not in s: raise SystemExit("marker missing")
s=s.replace(marker,ins+marker,1)
p.write_text(s,encoding="utf-8")
