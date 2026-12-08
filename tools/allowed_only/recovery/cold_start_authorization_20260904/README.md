# Preserve cold-start authorization recipes and diagnostics

Recovered method/test effects and embedded pins correspond to this published change; archive modification times are supporting unzoned observations.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `recipes/click_home.py`: CDP Home navigation helper. Redundant with generic label navigation after supplying Home; retain mapping to the generalized helper.
- `recipes/click_nav.py`: CDP navigation by caller-supplied aria label.
- `recipes/direct_pin_patch.py`: Patch stored APK native bytes directly, maintain local/central ZIP CRC, and validate CRC and expected pin counts.
- `recipes/direct_pin_patch_inplace.py`: In-place mmap variation of the native pin patch with explicit scratch-file moves/deletes; retain algorithm and validation as a historical recipe, never run against recovered inputs.
- `recipes/eval_expr.py`: General localhost CDP Runtime.evaluate helper; consolidate shared websocket transport from diagnostic variants.
- `recipes/eval_home.py`: Inspect tile text/layout and allowed-only readiness on Home; historical diagnostic method, no captured account data embedded.
- `recipes/eval_nav.py`: Inspect Home navigation element/ancestors to derive a stable selector.
- `recipes/eval_summary.py`: Compact tile/readiness/focus summary expression; preserve useful metrics without captured account content.
- `recipes/fix_fixture.py`: Adjust synthetic test fixture text for exact DOM channel-name matching.
- `recipes/fresheye_patch1.py`: Tighten cold-start tile authorization to exact channel-name lines and adjust tests.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.
