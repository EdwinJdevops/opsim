# Post-alpha decision: validate the recovery checks before expanding infrastructure

Date: 2026-12-03. The alpha release is public. This document separates evidence,
product hypotheses and future requirements. The frozen alpha runtime is unchanged.
Main now contains a bounded [portable data-checker experiment](PORTABLE_CHECKER.md)
with the current fixture as its first exporter. It does not establish another
application's integration, user demand or a unique capability absent elsewhere.

## What the current artifact proves and does not prove

The HTTP/SQLite exercise and retained negative controls demonstrate selected
recovery obligations and specific failures of earlier checks. The persistence
model has bounded, internally calibrated evidence. These results do not establish
production incident fidelity, broad senior-engineer competence, independent
correctness, user demand, or hiring validity. One synthetic fixture is a narrow
surface: that limitation should be stated, not hidden behind more containers.

The release request remains practical: can an outside operator complete a session,
and can an outside reviewer find an incorrect verdict against frozen checks?
These are different questions from whether teams would adopt an engineering
simulator or use it for recruitment.

## Primary-source competitive checks

| Source | Observed overlap | Decision |
| --- | --- | --- |
| [SadServers scenario catalog](https://sadservers.com/scenarios) | Troubleshooting across Linux, databases, containers, Kubernetes and other technologies | Adding common Nginx/Docker/PostgreSQL tasks alone is not a demonstrated differentiator |
| [Killercoda creator documentation](https://killercoda.com/creators) | GitHub-backed scenarios, Linux/Kubernetes environments and verification scripts whose successful exit validates a step | Scenario-as-code and automated completion checks already exist; do not claim their invention |
| [KodeKloud Engineer description](https://support.kodekloud.com/what-is-kodekloud-engineer) | Practical tasks in a fictional organization with system and architecture context | Do not describe established alternatives as only passive videos |
| [OPM work-sample guidance](https://www.opm.gov/policy-data-oversight/assessment-and-selection/other-assessment-methods/work-samples-and-simulations/) and [assessment strategy](https://www.opm.gov/policy-data-oversight/assessment-and-selection/assessment-strategy/) | Work samples must relate to job tasks; validity concerns the inference made from assessment performance | A few endorsements, infrastructure complexity or a successful pilot cannot establish a general hiring/seniority score |

These checks use the providers' own documentation for product capabilities, not
independent measurements of customer outcomes. No comparative benchmark or
competitor superiority is claimed. No verified evidence supports treating VC
backing, an arbitrary star count, or a viral post as a necessary prerequisite for
this project's next pilot. Those are not release correctness requirements.

## Narrow differentiation hypothesis

Proposed value: make a recovery evaluator's obligations, rejected shortcuts and
known blind spots inspectable and reproducible. Preserve false acceptances and
false rejections, use an operation witness outside the failed application state,
and inspect loss before replay can recreate missing work. A reviewer should be
able to author an alternative repair without depending on its name or one supplied
solution.

This is a hypothesis about user value, not proof that competitors lack comparable
capabilities. The first audience is an exercise maintainer or team running a
rehearsal. Hiring use remains a separate validation problem.

## Next execution gate

1. An outside operator uses the frozen alpha, records every setup issue, hint and
   tool/AI intervention, completes the lifecycle and reports cleanup on issue #4.
2. A reviewer records expected verdicts first, submits a legitimate alternative
   and an unsafe repair against unchanged checks, and retains every outcome on
   issue #1. The storage model should receive its own assumption/implementation
   review. A new counterexample is useful evidence, not a failure to conceal.
3. Participants name the engineering task improved and whether they choose to
   return. The existing proposed expansion threshold remains three unaided
   outside runs and two teams choosing a second session. These are internal
   decision rules, not a statistically validated market metric.

As of the checked issue records on 2026-12-03, no outside result is recorded.
A sent invitation and a published release do not count as a completed session.
Do not generate a synthetic participant or call another internal test independent.

## When a second scenario is justified

Broader infrastructure realism is required before claiming broader infrastructure
coverage. Select one incident with an external user's evidence of relevance. State
the failed invariant and expected legitimate/unsafe outcomes before coding it.
Use only components needed to reproduce that mechanism and measure actual setup,
resource use and cleanup on the advertised runtime.

The optional [Procrastinate/PostgreSQL integration](PROCRASTINATE_INTEGRATION.md)
now exercises the business-effect/queue-completion boundary with real worker
processes. Its declared cases include unsafe retries, idempotency retrofit and
reconciliation before retry. All eight expected outcomes matched on hosted
execution. It is an internal technical experiment with a task application authored
here; an outside user's application, repeat use and demand remain unvalidated.

For any future hiring study, define the target job/tasks, administration and
scoring rules, assessor agreement and appropriate validity evidence with qualified
assessment expertise. Keep participant feedback distinct from performance
prediction. No public hiring leaderboard or automated rejection score is planned
for this alpha.

## Release discipline

The tag `v0.1.0-alpha.1` is a frozen source distribution, not production certification.
Do not silently move it. Keep subsequent evidence and changes on later commits.
The [release contract](ALPHA_RELEASE.md), [business validation contract](BUSINESS_VALIDATION.md)
and [security boundary](../SECURITY.md) remain authoritative for current use.
