# Preserve playback-confirmation tests and build recipe

Recovered method/test effects and embedded pins correspond to this published change; archive modification times are supporting unzoned observations.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `recipes/patch_ack_test.py`: Add DIAL playback acknowledgement assertions to the allowed-only test; retain the intermediate test recipe.
- `recipes/patch_playback_confirmation.py`: Add playback acknowledgement state/posting, alarm retry checks and matching helper manifest version; preserve intermediate recipe because later confirmation logic evolved.
- `recipes/repin_dd.py`: Repin a recovered APK native-library CDN loader from 35844f6ac to ddd62dfbe and remove obsolete signature metadata.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.
