# Receiver deployment

GistLink carries payloads. Use an authenticated transport with your existing
service identity and authorization system when communicating over an untrusted
network. For IP services, use TLS with certificate verification through your
platform or Python's `ssl.create_default_context`; use mutual TLS when both ends
must authenticate. Do not disable hostname checks or use `CERT_NONE`. A one-way
radio still needs deployment-specific key provisioning and access controls.
Encryption of a custom one-way transport is outside this payload format.

## Receiver budgets

Receivers reject inputs above 8 MiB and decompressed output above 16 MiB. LZMA
and zstd decompression windows are limited to 128 MiB. Python and native paths
apply these limits before allocating from declared lengths, including mission
dictionaries and Codec2 frame counts. The `fast` extra now uses `zstandard`, the
same bounded binding as mission dictionaries; reinstall the extra when upgrading.

Fountain decoding caps K and packet count at 65,535, symbol size at 16 bytes,
equation edges at 1,000,000, and charged work at 10,000,000 units, with a
cooperatively checked five-second deadline. Limits raise `DecodeLimitError`
(a `ValueError`); `unpack_stream` reports an unsuccessful decode. Some large or
pathological messages may now be rejected instead of consuming unbounded work.
Compression rejects source inputs above 16 MiB. The smaller wire-format atom
limit still applies to individual messages.

These are per-call budgets, not a total process memory cap or a hard deadline
for every native/library call. Use a restricted worker with an OS memory/CPU
limit, a supervisor deadline and bounded request concurrency for hostile-input
services. On Linux, run the receiver as an ordinary service user and set
`MemoryMax`, `CPUQuota` and task limits in the service manager. Calibrate the
limits on representative traffic; don't silently retry a budget failure without
a bound. Windows services should use an equivalent restricted Job Object.

## Command keys and replay state

Provision a separate 32-byte random key per link using your deployment's secret
manager. For CLI tools, use `--key-file PATH` rather than putting a secret in
process arguments or shell history. The key file contains 32 raw bytes, not hex.
On POSIX it must be owned by the receiver user and have no group/other access.
On Windows, restrict its ACL to the receiver identity and administrators.

Keep keys, state, and the state sidecar lock in a private directory on local,
durable storage. Do not use network filesystems or alternate path aliases for
the same state file. All writers must use the same absolute state path.
Sidecar locks are nonblocking: a competing writer fails closed. Never remove or
replace the lock file while receivers are running.

Provision a new link deliberately, before accepting operational traffic:

```python
from gistlink.commands import PersistentReplayGuard

# Provision once. The initial high-water mark must match the sender's history.
guard = PersistentReplayGuard("/var/lib/gistlink/uplink.json", "link-1")
guard.validate(0)

# Subsequent starts must find both the file and the named link.
guard = PersistentReplayGuard(
    "/var/lib/gistlink/uplink.json", "link-1", require_existing=True
)
```

`gistlink unpack --replay-state PATH --link-id ID --key-file KEY INPUT` requires
existing state by default. `--initialize-replay-state` explicitly provisions a
new file/link; use it only during a controlled initial setup.

Validation reloads the high-water mark under the same OS lock as its durable
commit. Stale guard instances cannot overwrite a newer counter. State uses
fsync plus atomic replacement and POSIX directory fsync; Windows uses a
write-through `MoveFileExW` replacement after flushing the file. Failures refuse
the command. These APIs do not establish the power-loss behavior of your storage.

Before executing a command, require `authenticated=True` and `fresh=True`, check
the allowed command and parameter ranges for your target, and pass it through
your hardware interlocks. GistLink does not authorize physical actions.

## Recovery

Stop every receiver and sender before restoring state. Restoring an old counter
can permit a replay; use the highest known accepted counter from authoritative
operational records, never a guessed or lower value. If the high-water mark is
unknown, provision a new key and link identity instead. Preserve old state for
investigation and start the new receiver in strict existing-state mode. Test a
restart and a repeated command before resuming operations.

## Qualification and release

The default [receiver qualification baseline](QUALIFICATION.md) is Ubuntu 24.04
x86-64 with GNU Radio/gr-satellites. The RF bench reference is a UHD-supported
USRP B210; physical RF acceptance remains separate.

CI covers Python 3.9–3.13, a no-extras install, Windows/macOS runtime tests,
Codec2, the independent `spacepackets` parser, and the native libfec CCSDS
RS(255,223) implementation. Tests exchange data in both encoder/decoder
directions and correct injected channel errors. This establishes software-layer
interoperability; it is not a demodulator, radio, full ground-station, or physical
hardware acceptance test. Run those tests against the named deployment target
before operational use.

Distribution artifacts are built and checked on Linux, Windows, and macOS.
PyPI uses trusted publishing through the `pypi` GitHub environment. The PyPI
project owner must register `gistlink` and `gistlink-native` (or pending projects)
with owner `CodeDriveRepeat`, repository `gistlink`, workflow
`build_wheels.yml`, environment `pypi`. See
[PyPI trusted publishers](https://docs.pypi.org/trusted-publishers/adding-a-publisher/).
The account-side registration cannot be performed with GitHub repository access.
A GitHub release triggers publication; manual build dispatch never uploads to PyPI.

Based on work by [AstralCompression Creator](https://github.com/tomblanchard312/astralcompression).
