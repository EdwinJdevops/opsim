# Security and execution boundary

This is an experimental, trusted-local recovery exercise. It is not a sandbox,
a hosted training service, or an attested assessment environment.

## Supported release scope

Only the latest alpha is considered for fixes during this phase. There is no
long-term support branch, security support term, response-time commitment, or
claim of a completed independent security audit.

The HTTP fixture binds to loopback, uses a generated fixture token and processes
synthetic data. Do not expose it through public interfaces or tunnels. Repair
modules execute as the calling user and can access that user's files and network.
Run reviewed code in a disposable environment without production credentials.
Same-user hashes, session manifests and transcripts are not trusted attestation
against an operator controlling the host.

Optional fault probes use a compiler, dynamic interposition or a fresh private
mount/user namespace. Read their individual contracts before running them. Frozen
unsafe controls under `audit/` and `legacy/` are retained for reproducing failures;
they are not supported service implementations. Do not preload a fault library
outside its owned test subprocesses or target an existing filesystem/device.

## Report a problem

For a reproducible synthetic-fixture correctness or cleanup defect, open a GitHub
issue with the exact commit, runtime, commands, expected/observed behavior and
sanitized evidence. An invalid execution is not an engineer's failed score.

For a report containing a potential security exploit, credentials or private data,
use GitHub's private vulnerability reporting option if the repository's Security
page offers it. Do not publish those details in an issue. If that option is not
available, use a verified maintainer contact to arrange a private channel before
sharing sensitive material. The project does not currently publish a dedicated
security inbox or promise a response deadline.

## Known boundaries

PID identity checks and pidfds reduce accidental stale-process signaling. They do
not defend against a malicious same-user process. Forced recorder/host death or an
unwritable evidence filesystem can prevent final reporting and cleanup. The
persistence model covers declared atomic synchronization transitions, not physical
power loss, arbitrary writeback schedules, torn sectors, or the operator's state
files. Do not infer production reliability from an alpha release or passing tests.
