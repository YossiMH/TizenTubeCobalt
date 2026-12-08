# Preserve allowed-only XHR investigation and device observations

Recovered method/test effects and embedded pins correspond to this published change; archive modification times are supporting unzoned observations.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `recipes/fix_xhr.js`: Intermediate installXhr retry/getter interception recipe. Its complete inserted body is not an exact substring of either 29aea15 or the archive source base, so preserve as a distinct historical prototype.
- `recipes/live_check.js`: Check signed-out/signed-in filtering against recorded live browse/search fixtures. Same body as live_check2 after import path and EOL normalization; preserve one parameterized historical check.
- `recipes/live_check2.js`: Second runtime import target for live_check; consolidate with the first variant while retaining both source hashes and import-target difference.
- `recipes/live_check3.js`: Trace surviving video-to-channel relationships to detect allowlist leaks. Parameterize fixed sample IDs and use synthetic fixtures in Git.
- `recipes/scratch_scanapk.py`: Inspect recovered APK package/label/native loader pins across builds. Preserve this useful read-only inspection recipe with input paths parameterized.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.
