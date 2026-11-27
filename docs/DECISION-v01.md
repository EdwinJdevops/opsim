# Decision: qualify incident recovery before expanding the simulator

Date: 2026-11-22. Status: conditional prototype decision, not product validation.

## Product thesis

Build a compact collection of incident rehearsals whose repair evaluators are
tested against explicit unsafe repair variants. Every package ships the defect,
observable symptoms, multiple valid repairs, bad-repair controls, an executable
recovery contract, and evidence explaining the verdict.

The proposed initial user is the engineer responsible for Kubernetes on-call
onboarding or team rehearsals. The first fixture tests an application-level
recovery contract before adding Kubernetes. Kubernetes deployment itself is
not the experimental question yet.

The promise to test is: a team can reuse the exercise and inspect its verdict
with less work than maintaining its own equivalent rehearsal. The specific
potential distinction is evaluator qualification and portability with a compact
runtime, not inventing fault injection or correctness checking.

Do not claim unprecedented technology. We have not established an unserved
market, independent novelty, a defensible moat, or an industry standard.

## Prior art inspected

All links were checked on 2026-11-22. These are primary sources; repository and
paper claims are attributed to their authors and are not independent execution results.

1. [SREGym paper, May 2026](https://arxiv.org/html/2605.07161v1), section 2.5 and
   appendix B: problem-specific mitigation oracles check live system/application
   state; the paper discusses reward hacking and separates the injection plane.
   Implication: “verify real recovery” and “reject score gaming” are already
   explicit design objectives in prior art.
2. [SREGym repository](https://github.com/SREGym/SREGym): existing live incident
   environment, extensibility, and local execution profiles. Inspect integration
   options before deciding to build a second full incident runtime.
3. [Chaos Toolkit experiment specification](https://chaostoolkit.org/reference/api/experiment/):
   steady-state hypotheses, probes, actions, and rollbacks. Implication: a
   declarative incident format alone is insufficient differentiation.
4. [Jepsen correctness tutorial](https://github.com/jepsen-io/jepsen/blob/main/doc/tutorial/04-checker.md):
   history checked against an abstract behavior model. Implication: correctness
   histories and invariants are established techniques, not a novel invention here.
5. [AIOpsLab](https://github.com/microsoft/AIOpsLab): application, task, fault,
   workload, evaluator. Implication: investigate sharing incident packages or
   evaluator contributions rather than rebuilding its scope.
6. [SadServers FAQ](https://sadservers.com/faq): troubleshooting, automated
   checks, and business interview workflows already exist.

No live execution of these competing tools was performed. No defect was
demonstrated in their evaluators. This fixture only compares our own recovery
contract to our own deliberately weak health/alert baseline.

## Execution boundary

- Keep the initial runner and content local, inspectable, and usable without an account.
- Use the existing Python standard library for this question. The intended Go
  product CLI is deferred until the experimental scope and user demand justify it.
- Add one pinned Kind profile only after proving the evaluator contract is useful.
- Make cloud emulation, Cilium, GitOps, and observability backends scenario capabilities.
- Do not build a standalone developer platform or run paid AI services in this phase.
- Avoid privileged host-level failure scenarios until an isolated execution backend exists.

## First three candidate incidents

These are proposed incident families, not three implemented labs.

| Incident family | Misleading repair | Evidence needed for acceptance |
| --- | --- | --- |
| Worker backlog after a configuration change | Delete pending work or bypass authentication | Previously accepted work completes; duplicate effects rejected; auth preserved; process restart retains history |
| Failed rollout with a tempting rollback | Revert application while losing prior writes | Declared compatibility behavior, retained preexisting data, old/new client probes, repeat rollout/rollback checks |
| Network identity or policy regression | Restore traffic by disabling the policy | Intended path works and prohibited caller/path remains denied; checks run again after workload recreation |

The delivered probe only covers part of the first row. None of the rows has
yet established production fidelity, learning benefit, or a hiring signal.

## Three hypotheses to test independently

H1 — Technical: explicit negative repair controls catch false acceptance that
our chosen baseline misses. This package tests H1 in one authored fixture only.

H2 — Practical: an external engineer can run, interpret, and modify the exercise
without maintainer intervention. This remains untested.

H3 — Adoption: a team chooses to schedule another rehearsal using the package
and/or contributes a work-relevant variant. This remains untested.

No inference from H1 to H2/H3 is justified. A working demo is not evidence of buyers.

## Proposed next gates

These counts and time budgets are founder-selected decision rules, not
statistical confidence targets or industry requirements.

1. Run the same eight-case matrix three times; retain raw results and all invalid runs.
   Inspect failures rather than discarding them. Add direct mutations for
   missing, duplicate, corrupt, unexpected and unfinished work, plus missing evidence.
2. Ask three independent engineers to run the fixture on their own machines
   and explain two verdicts from the evidence. Record setup interventions,
   ambiguous outcomes, machine/runtime, and what they would change. Do not
   claim 8 GB support until measured on an 8 GB machine.
3. Have an external contributor author a valid repair and an unsafe repair
   that the original author did not preselect. Accept legitimate alternatives;
   investigate every false rejection. Measure this before publishing difficulty labels.
4. Build one equivalent rehearsal in the closest existing tool that allows it.
   Compare authoring effort, setup interventions, semantic checks, cleanup,
   and the actual decision supported. Do not compare our feature list to
   an intentionally weak implementation and call it competitor outperformance.
5. Seek two platform teams willing to run a session using a relevant incident.
   A second voluntary session or maintained internal variant is stronger evidence
   than stars, compliments, registrations, or a non-binding expression of interest.
6. If an upstream project supports the full use case with little added work,
   publish the incident/evaluator pack there. A useful maintained contribution
   is preferable to manufacturing a reason for a separate orchestration engine.

## Recruitment and hiring use

Use an assessment artifact to support a conversation: scope/version, disclosed
AI assistance, operations performed, passed/failed/unmeasured invariants, and
observed limits. No global seniority score and no unsupported “production ready” badge.

For self-practice, open answers and checks are desirable. For hiring, an employer
controls the environment and administration; the candidate cannot provide their
own trusted execution attestation. Fixed public tasks are vulnerable to prior
exposure. Variants and human review help, but do not prove predictive validity.

Only approach hiring managers after they agree which job behaviors matter and
after the task/rubric has been reviewed by people doing that job. Validate rater
agreement, accessibility, and the declared assistance policy. A local result is
evidence of one exercise, not an established measure of employment performance.

No outreach was sent and no external adoption is claimed in this delivery.

## Suggested concise pilot invitation (unsent)

“I am testing a small, open incident rehearsal that distinguishes an available
service from a safe recovery. Could you run one exercise and tell me whether
its recovery checks resemble decisions your team actually makes? I will record
setup failures and false verdicts. If it is useful, we can adapt one incident
with your permission and compare it with your current rehearsal method.”

## Commercial boundary

Retain open local exercises. Explore paid company-specific incident adaptation,
facilitation, controlled administration, and maintenance only after repeat demand.
These are possible business models, not validated revenue. Do not build a SaaS
control plane or price an enterprise product based on this fixture.
