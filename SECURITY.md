# Deployment security

GistLink is a payload format and reference library, not a secure transport.
CRCs detect accidental corruption. They do not authenticate a sender. Payloads
are not encrypted. Use an authenticated, encrypted transport when required.

Decode untrusted traffic in a separate process with enforced memory, CPU and
input-size limits. The current compression APIs do not impose a universal
output-size or execution-time budget; a small compressed input can expand
substantially. A container length field is untrusted input, not a resource limit.
Do not expose decoding directly in an unrestricted network-facing service.

For commands, provide a key and check authentication and freshness before acting.
Use one persistent replay-state writer per file, keep the file on durable storage,
and protect it from modification or deletion. After provisioning a link, use
`PersistentReplayGuard(path, link_id, require_existing=True)` so a missing file or
mistyped link does not silently begin a new counter history. CLI `unpack` can
initialize a new file; operational receivers should use the strict API.
Directory fsync is enforced on POSIX. Windows does not provide that guarantee
through this implementation; validate durability on your target before commanding
hardware. An authenticated message alone is not assurance that an action is safe.

Voice processing, ground-station interoperability and operational hardware need
separate qualification. Primary mission flight software is outside the supported
scope. See [release limits](RELEASE_NOTES.md#scope-and-limits).

Report reproducible defects through the repository's
[security reporting page](https://github.com/CodeDriveRepeat/gistlink/security).
Do not include private keys, replay-state files or sensitive payloads in reports.
