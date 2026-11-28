# Remaining engineering and adoption gates

Updated: 2026-11-28. Current artifact: an experimental single-host recovery exercise.
This is not a production platform, certification, or validated hiring assessment.
The priorities below are engineering decisions, not market statistics.

| Gate | Current evidence or gap | Evidence required to close the gate |
| --- | --- | --- |
| Evaluator validity | Internal repairs and controls share authorship; independent review issue #1 remains open | An outside reviewer records expected outcomes first, runs without grader changes, and submits a valid alternative and an unsafe repair; investigate every false acceptance/rejection |
| SQLite storage behavior | Explicit settings, storage fault probes and a calibrated sync-shadow model have internal evidence; the finite model matches 42 expected outcomes and eight primitive controls | Obtain independent review of the model, extend persistence schedules and validate physical-device behavior and broader filesystem/runtime combinations; physical power-loss claims remain out of scope |
| Operator workflow | Persistent lifecycle and participant-command capture are internally tested; recorder fallback cleanup is separate from participant cleanup | An outside engineer completes the full session without intervention, records confusing behavior and verifies cleanup; tracked in issue #4 |
| Reproducibility and laptop budget | Specific Linux runs exist; no validated minimum RAM or complete OS/Python matrix | Fresh unassisted runs with recorded runtime versions, cold setup time, peak process/resource measurements and cleanup checks on each advertised platform; publish failures and supported limits |
| Safe execution boundary | Repair modules execute with the user's permissions and can access the grader | Keep submissions trusted and review code before running; before accepting arbitrary uploads, build and adversarially test process/host isolation, restricted mounts/network and resource limits; never market local digests as remote attestation |
| Practical team value | One synthetic fixture; no completed independent participant or repeat team use is claimed | Outside users name the task it improves, finish unaided and choose to reuse it; proposed gates remain three unassisted outside runs and two teams choosing a second session |
| Release and maintenance | Public source, license, protocol and manual validation exist; compatibility/support contract is unfinished | Define supported runtimes, version report/scenario formats, preserve evidence per revision, and exercise scenario compatibility and release/rollback procedures before calling it stable |
| Hiring validity | No evidence establishes a portable engineer-seniority score or prediction of job performance | A separate assessment study with job-related criteria, consistent administration, reviewer agreement, accessibility/accommodation procedures and documented limitations; do not use current verdicts as an automated hiring filter |

## Execution order

1. Retain the implemented storage/operator revision and its passing internal evidence.
2. Independently review the [declared persistence model](PERSISTENCE_MODEL.md), then
   extend its schedules/storage backends before broader durability claims. Its
   existing internal execution does not certify physical power-loss behavior.
3. Complete one outside review against a named frozen revision. Fix the contract or
   grader when evidence requires it; preserve the failed revision.
4. Run unassisted setup and a repeat team session. Use the result to decide whether
   a second scenario is worth maintaining.
5. Stabilize the runtime/release contract and contribution checks for demonstrated
   use cases. Expand infrastructure only when a scenario requires it.

Production kernel/network simulation, a bundled developer platform and AI-agent
tracks remain outside the implemented artifact. The original full-stack proposal
cannot be described as shipped. More components would increase the work to validate
without closing the evaluator or adoption gates above.

## Decision rules

An accepted unsafe repair within the declared contract is a blocker for relying on
that evaluator revision. An invalid run is not a rejected engineer. A graceful
restart is not a process crash, and a process crash is not loss of host power.
Three repeated internal runs do not equal three independent reviews.

The project is already public for experimental review. These gates govern stronger
reliability, platform-support, adoption and assessment claims; they do not imply
that every possible infrastructure feature must be built before someone can try it.
