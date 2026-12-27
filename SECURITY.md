# Deployment security

GistLink is a payload format and reference library, not a secure transport.
CRCs detect accidental corruption; they do not authenticate a sender. Payloads
are not encrypted. Use a verified authenticated transport when required.

Receiver entry points bound input and decompressed output sizes, compression
windows and fountain work. Native transforms and dictionary/voice decoders also
apply limits. Hostile-input services must still isolate workers and bound total
process resources and concurrent requests. See [receiver budgets](docs/DEPLOYMENT.md).

For commands, supply a protected key file or provision keys through your service's
secret manager. Authenticate and check freshness before applying target-specific
authorization and hardware interlocks. Replay state validation and durable commit
are serialized with an OS sidecar lock; strict existing-state loading is the CLI
default. Preserve the lock file, use local storage, and follow the
[provisioning and recovery procedure](docs/DEPLOYMENT.md).

Codec2, independent packet parsing and libfec interoperability are covered by
software acceptance tests. Ground-station/radio and operational hardware still
need qualification against the named deployment. Primary flight software remains
outside scope. See [release limits](RELEASE_NOTES.md#scope-and-limits).

Report reproducible defects through the repository's
[security reporting page](https://github.com/CodeDriveRepeat/gistlink/security).
Do not include private keys, replay-state files or sensitive payloads in reports.

Based on work by [AstralCompression Creator](https://github.com/tomblanchard312/astralcompression).
