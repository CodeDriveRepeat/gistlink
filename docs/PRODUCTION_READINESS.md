# Production readiness review

Reviewed 2026-12-27 against `CodeDriveRepeat/gistlink` main, starting at
`97e6207`. This is a source, packaging and local runtime review, not operational
qualification.

## Assessment

Suitable for controlled ground tooling and testbed evaluation with the deployment
controls below. **Not approved for unrestricted untrusted-input services, primary
flight software, or commanding operational hardware without target qualification.**
The package identifies as Beta rather than claiming Production/Stable.
Code-level gates have been hardened; deployment qualification remains explicit.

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

## Gate follow-up

The follow-up adds receiver resource budgets, interprocess replay-state locking,
strict CLI state provisioning, protected key-file input, Windows write-through
state replacement, real Codec2 tests and independent CCSDS/libfec loopbacks.
See [deployment procedures](DEPLOYMENT.md) for limits, provisioning and recovery.

| Gate | Software status | Deployment condition |
| --- | --- | --- |
| Resource exhaustion | Input/output/window caps cover Python, dictionaries, Codec2 and native paths. Fountain decoding has edge/work/time budgets. CLI reads and framing decoders cap input before processing. | Hostile-input services must still enforce a total OS process budget, supervisor deadline and bounded concurrency. |
| Replay-state ownership | OS sidecar locks serialize reload/check/commit, stale instances cannot overwrite newer state, missing live state fails closed, and CLI initialization is explicit. Windows replacement uses `MoveFileExW` with write-through. | Protect directory/key ACLs and validate crash/power-loss behavior on the actual storage. Do not alias state paths or remove a live lock file. |
| Transport and command safety | Protected `--key-file` input avoids command-line secrets. Provisioning, transport verification, authorization, interlocks and recovery requirements are documented. | The application's transport identity, authorization policy and physical interlocks cannot be qualified without its deployment target. |
| Interoperability and voice | Codec2 1200/2400 bps pipelines and malformed-frame rejection pass against real Codec2. Packet headers roundtrip through independent `spacepackets`; RS(255,223) codewords and correction of 16 symbol errors interoperate with native libfec. | The selected GNU Radio/gr-satellites CCSDS receiver also passes clean, correctable and uncorrectable software loopbacks; see [qualification evidence](QUALIFICATION.md). RF/demodulator and physical hardware acceptance remain open. |
| Distribution coverage | Linux, Windows and both macOS architecture builds passed in the initial [distribution run](https://github.com/CodeDriveRepeat/gistlink/actions/runs/52121183667). CI now also runs native runtime tests on Windows/macOS, with a dedicated voice/interoperability job. | PyPI account-side trusted-publisher registration is required for the first upload. No PyPI credentials are configured and `gistlink` has no public distribution as checked on 2026-12-27. |

Repository-side PyPI trusted publishing is configured with an OIDC-only `pypi`
environment job. The account owner must register both projects using the exact
settings in [DEPLOYMENT.md](DEPLOYMENT.md#qualification-and-release); GitHub access
does not grant PyPI account access. Manual build dispatch does not publish.
These conditions are not claims of operational qualification.

## Evidence

- Python 3.12/Linux with native extension, Reed-Solomon, dictionaries, zstd and
  NumPy, Codec2, spacepackets and libfec: **396 passed, none skipped**, including real Codec2 and libfec. Expected fallback
  warnings cover non-UTF-8 text hints.
- Python core without those extras: **322 passed, 60 skipped** (optional paths).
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
  NumPy 2.5.5 and pycodec2 4.1.1: no known vulnerabilities reported.
- RustSec auditing identified advisories in the old zstd dependency chain. The
  native lockfile now resolves zstd 0.13.6, zstd-safe 7.4.2 and zstd-sys
  2.2.1 (zstd 1.6.0); a follow-up `cargo audit` reported no advisories. The
  lockfile is committed, builds use `--locked`, and CI repeats the audit.
  Advisory checks cover these snapshots, not every allowed future version.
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
