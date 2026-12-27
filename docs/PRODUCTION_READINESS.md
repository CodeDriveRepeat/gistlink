# Production readiness review

Reviewed 2026-12-27 against `CodeDriveRepeat/gistlink` main, starting at
`97e6207`. This is a source, packaging and local runtime review, not operational
qualification.

## Assessment

Suitable for controlled ground tooling and testbed evaluation with the deployment
controls below. **Not approved for unrestricted untrusted-input services, primary
flight software, or commanding operational hardware without target qualification.**
The package now identifies as Beta rather than claiming Production/Stable.

## Findings addressed

| Priority | Finding | Resolution and verification |
| --- | --- | --- |
| P1 | A failed passthrough entropy decode could return compressed bytes as recovered data; exact text/passthrough lengths were not checked. | Decode errors propagate, coders are honored without guessing alternatives, and exact transforms validate declared v3 lengths. Corruption and length regressions pass. |
| P1 | Native text compression normalized irregular capitalization; empty native telemetry could panic. | Preserve mixed case and reject empty native telemetry explicitly. Direct native and public API regression tests pass; five previously skipped native text tests now run. |
| P1 | Replay state accepted unsupported versions and invalid structures/counters; strict loading did not require the named link. POSIX directory-sync errors were ignored. | Validate the persisted format and counter range, require the link when requested, and refuse acceptance on directory-sync failure. Restart, malformed-state and durable-write regressions pass. |
| P2 | Malformed fountain headers could raise before the decoder's error handling; atom version was selected independently of the replicated header. | Validate symbol size, K, payload size and gist length before decoding; vote on header and version together. Malformed-header and majority-vote regressions pass. |
| P2 | Recovery CLI commands could signal success with no recovered message. Binary output writes truncated existing files before completing. | Failed/incomplete recovery returns nonzero; binary output is written to a temporary file and replaced atomically after flush/fsync. Existing output survives a failed replacement. |
| P2 | Native release workflow used architecture labels as Rust triples, an incorrect sdist command, nested download artifacts, and omitted the core package. | Use platform targets through maturin-action, `maturin sdist`, flattened artifacts and core wheel/sdist builds. Local builds and metadata checks pass; hosted release matrix remains a separate gate. |
| P2 | Metadata advertised plain MIT despite the attribution clause, referenced an old repository, and allowed unintended package discovery. Native distributions lacked explicit license metadata. | Preserve the original license, use a custom LicenseRef in core metadata, include the native license/readme, update URLs and restrict package discovery to `gistlink`. |
| P2 | CI did not independently exercise the no-extras install, and Ubuntu latest no longer offered Python 3.9. | Add a core-only job and Python 3.13 to the native test matrix; pin test runners to Ubuntu 22.04 to retain Python 3.9 coverage. |

CLI compatibility change: `unpack`, `unpack-file`, `unpack-voice`, `unwrap-sp` and
`deframe-tm` now return failure for incomplete recovery; `decode-rs` returns
failure if any codewords remain uncorrectable. Consumers can still inspect the
printed best-effort result. Unknown container versions and incorrectly labelled
entropy coders are rejected rather than guessed.

## Deployment gates still open

| Gate | Required before use | Owner |
| --- | --- | --- |
| Resource exhaustion | Enforce input-size, memory and CPU limits in an isolated decoding process. Decompression and fountain solving do not have universal in-library resource budgets. | Integrator |
| Replay-state ownership | One writer per file, protected durable state, strict `require_existing=True` after provisioning, and a documented backup/recovery procedure. Windows rename durability is not established by this implementation. | Receiver operator |
| Transport and command safety | Provide transport confidentiality/authentication as needed; validate key provisioning, command authorization and hardware safety outside the codec. No independent cryptographic assurance is claimed. | Integrator |
| Interoperability and voice | Run an actual ground-station loopback and Codec2 integration tests on deployment targets. | Maintainer/integrator |
| Distribution coverage | Validate Windows/macOS wheels and the hosted release matrix before a package release. PyPI credentials/ownership and actual publication were not tested; no release or PyPI upload was requested here. | Maintainer |

These are release conditions, not claims of completed validation. See
[SECURITY.md](../SECURITY.md) and [release limits](../RELEASE_NOTES.md#scope-and-limits).

## Evidence

- Python 3.12/Linux with native extension, Reed-Solomon, dictionaries, zstd and
  NumPy: **376 passed, 1 skipped**. The skip requires Codec2. Expected fallback
  warnings cover non-UTF-8 text hints and legacy telemetry length errors.
- Python core without those extras: **309 passed, 54 skipped** (optional paths).
- `flake8 gistlink/ tests/ benchmarks/ --config=setup.cfg`: passed.
- `actionlint` on all workflows: passed.
- `examples/usage.py`: completed successfully with the native extension.
- A clean virtual environment installed the core wheel and ran the site's
  pack/simulate/unpack example successfully, without optional dependencies.
  Wheel contents include only the intended package and its metadata/license.
- Core wheel/sdist and native wheel/sdist built locally. Metadata validated with
  `twine check --strict`. The native Linux wheel built here targets manylinux
  2.34; the release workflow uses maturin's manylinux builder for portability.
- Advisory check of tested runtime versions reedsolo 1.7.0, zstandard 0.26.0,
  zstd 1.5.7.2 and NumPy 2.5.5: no known vulnerabilities reported. This does not
  cover every allowed version, Codec2 or the Rust dependency graph.
- Chromium at 1440, 768, 390 and 320 pixel widths: no horizontal overflow or
  JavaScript errors; internal anchors and 0/40/100% loss controls passed.
  Screenshots inspected. The probability illustration is explicitly labelled,
  uses no external scripts/fonts and sends no payloads to a service.

## Website operation

`site/` is a static site, deployed by `.github/workflows/pages.yml` to
<https://codedriverepeat.github.io/gistlink/>. Set the Pages source to GitHub
Actions. Pushes changing the site or its workflow redeploy it; manual dispatch is
also available. Only `site/` is uploaded, excluding source, local environments and
build output. The site links to the live repository documentation and includes
the original attribution. Serve it locally with `python -m http.server --directory
site` for preview.
