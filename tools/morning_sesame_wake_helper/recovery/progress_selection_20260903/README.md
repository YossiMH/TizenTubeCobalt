# Preserve morning progress-selection experiments

Recovered method/test effects and embedded pins correspond to this published change; archive modification times are supporting unzoned observations.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `recipes/dial_progress_test.py`: Post a small ms_progress payload to the local DIAL receiver; retain procedure with synthetic media IDs.
- `recipes/eval_progress.py`: Inspect duration, watched/resume state and renderer structure for progress selection. Parameterize public sample channel/video references because their account association is private.
- `recipes/eval_renderers.py`: Inspect response fragment around one test renderer. Preserve the query/extraction method with synthetic placeholders.
- `recipes/eval_state.py`: Inspect readiness/subscription/video mapping state for morning playback. Parameterize sample identifiers.
- `recipes/history_probe.py`: Probe history response for a test video. Contains a likely context-key typo (contex) and authenticated-response extraction; retain only as labeled historical experiment with redacted identifiers.
- `recipes/patch_morning_activity.py`: Add deferred account-progress selection and candidate serialization. This patch emits malformed Java in serializeCandidates (unbalanced getKey/append call); preserve as an intermediate experiment, not production source.
- `recipes/patch_progress.py`: Collect resume percentages and publish morning progress through local DIAL; intermediate state before later acknowledgement changes.
- `recipes/patch_progress_test.py`: Add synthetic resume-progress fixture and expected watched percentages.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.
