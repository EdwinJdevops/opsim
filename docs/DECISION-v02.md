# Decision after the v0.2 audit and execution

Date: 2026-11-22. Scope: internal engineering results, no external adoption.

## Findings

1. The v0.1 evaluator accepted two authored restart regressions: authentication
   and conflicting replay behavior were not rechecked after restart. These
   omissions were reproduced against frozen v0.1 source. The v0.2 evaluator
   rejects both and adds regression tests.
2. Three authored valid repairs and eight authored negative controls now
   constitute the native matrix. Repetition checks deterministic classification
   on this host; they do not provide independent coverage or user validation.
3. Existing Chaos Toolkit executed all eleven cases with the same fixture-specific
   evaluator and produced matching verdicts. This supplies no technical justification
   for replacing its orchestration. It is not an independent oracle comparison.

## Recommendation

Proceed as an incident/evaluator content pack, with a small local runner and
an existing-framework adapter. Test whether external engineers can author useful
new repairs against a frozen evaluator. Defer a new general-purpose orchestration
engine, broad curriculum, cloud twin, IDP, hosted control plane and hiring score.

A separate product may become justified by measured setup friction, inability
to express a needed incident, or repeat team use that existing packaging cannot
serve. None of those advantages has been established here.

## Next gates and actual status

| Gate | Status |
| --- | --- |
| Internal audit of the first evaluator | Completed; two omissions found and addressed |
| Alternate valid repair without changing the checks | Completed internally; external authorship pending |
| Same incident under an existing framework | Completed for Chaos Toolkit with the shared evaluator |
| Three outside engineers complete setup unaided | Pending; zero completed reviews claimed |
| An outside engineer supplies a new valid and unsafe repair | Pending |
| Two teams voluntarily run a second session | Pending |
| Verified job-relevant hiring rubric and administration | Pending |
| Measured minimum-resource and non-Linux support | Pending |

The participant and team counts are proposed decision rules, not established
industry requirements or statistical confidence claims.

## Honest positioning

“Portable incident rehearsals with recovery checks tested against explicit unsafe
repairs.” This is an intended product description, not a novelty claim or promise
that all bad repairs are detected. SREGym, Jepsen and Chaos Toolkit already cover
important underlying concepts. The original prior-art notes remain in DECISION-v01.md.

## External-review handoff

The review protocol and trusted example modules are ready. No outreach was sent,
no public issue or pull request was opened, and no outside engineer or organization
has endorsed the package. Use the supplied unsent invitation to request feedback
on a concrete exercise; obtain permission before using employer incidents or names.

## Unsent invitation

“I am testing a small open incident rehearsal that distinguishes service availability
from recovery that preserves accepted work and authentication/replay behavior.
An internal audit already found and fixed two gaps in its checks. Could you run
one exercise on your machine and challenge the evaluator with an alternative
repair? I want setup failures and false verdicts recorded, not endorsements.”
