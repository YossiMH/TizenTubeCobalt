# Preserve Cast wake build recipes and recovered acceptance records

Cast wake fix a02d42050c6d601a851216b49c3aa06e14ace94f is the second parent of main merge bcae4362b470f5dfac3fec9a1a2a8cf42f411fa5. Attach the recovery after that existing trunk merge, preserving the default-branch insertion boundary.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `recipes/build_keyguard_v4.py`: Build KeyGuard APK through aapt2, javac, d8, zipalign and apksigner. Same procedure as v5 after version-name and EOL normalization; consolidate with a version parameter.
- `recipes/build_keyguard_v5.py`: Same build recipe as v4, with v5 output naming. Preserve one parameterized historical recipe and both source hashes/version labels.
- `recipes/patch_patcher.py`: Implement size-preserving AXML showWhenLocked substitution in the published APK patcher.
- `recipes/patch_patcher_test.py`: Add a binary-AXML fixture and size-preserving/idempotency assertions for the showWhenLocked patch.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.

## Binary and signing evidence

The inspected APKs are generated build stages. The compact receipts preserve every important payload distinction, final build hashes and public signing-certificate evidence. Two older KeyGuard DEX variants still need original-source/configuration accounting. Their two canonical APKs remain outside Git and are not declared disposable. Current public release asset bytes differ from the recovered final APKs. No exact current-release equality or fresh rebuild is claimed.
