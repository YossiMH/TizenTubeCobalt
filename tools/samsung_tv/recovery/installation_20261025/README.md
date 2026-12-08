# Preserve unfinished Samsung TV installation investigation

Discovery and inspection JSON record UTC events on2026-10-25, after the Sep18 base and before the Oct30 next trunk commit. This task remains unfinished.

This recovery was prepared on 2026-11-29 from the verified unpublished archive. The original untracked files did not retain Git authorship. The original names, SHA-256 values, observed modification fields and every source transformation are recorded in [provenance.json](provenance.json). The source research compared current main at `3f539fb362ef45d650a0908cf47a9b2a13f9574e`.

## Preserved material

- `plan.md`: Original unfinished installation plan.
- `discover.mjs`: Recovered discovery/inspection method with explicit private inputs.
- `inspect.mjs`: Recovered discovery/inspection method with explicit private inputs.

## Historical scope

The recipes preserve earlier implementation attempts and test/diagnostic methods beside their corresponding product change. Later production source and installed recovery integrations have evolved. These files are historical inputs: review their pinned assumptions and use a disposable checkout of the matching source before any replay. Some intermediate attempts intentionally remain unsuccessful; their limitations are described in the provenance record.

Absolute deleted-checkout paths become repository-relative paths. Explicit SDK/signing parameters replace machine-specific paths and embedded debug-signing defaults where applicable. Account-associated sample video IDs become distinct synthetic IDs. Original hashes preserve the connection to the recovered bytes. The source logic is otherwise retained, and parsing checks did not execute the recipes, build or install applications, contact a device, or reproduce historical test results.

## Samsung task state

The recorded target is a Tizen TV whose developer-mode field was off. The TCP/SDB probe reached the port but received a reset with no handshake response. The recovered material does not establish an installed restricted replacement. Follow the preserved plan: confirm developer access and compatibility, preserve the account-library restrictions and signed-out behavior, and verify a replacement before altering the existing YouTube installation.

The probe sources now require explicit `SAMSUNG_SUBNET`, `SAMSUNG_BIND_HOST`, optional `SAMSUNG_SKIP_HOST`, `SAMSUNG_TV_HOST`, and private output paths. Use `SAMSUNG_DISCOVERY_OUTPUT` or `SAMSUNG_INSPECTION_OUTPUT` for raw responses outside Git. The scripts were parsed during recovery and were not run against a network. Raw responses contain household network/device identifiers; only the sanitized factual record belongs here.
