# Production delivery acceptance review (#1883)

## Assumptions and scope

The reported gap concerns tasks whose accepted outcome includes production delivery. It does not change project topology, review authority, deployment permissions or the stated boundary of a scoped implementation, design or review task. The delivery parent retains custody through intended-target verification; finite children can return their accepted results as before.

## Source review

The new on-demand procedure centralizes target, owner, applicable release route, scoped holds, observed working result and proportionate persistence check. The definition of done, ticket lifecycle, merge and close-ticket procedures link to it conditionally. The resolver recognizes production delivery or closeout intent and explicit deployment language without selecting this procedure for unrelated code, planning, staging or read-only tasks. Exact project overlays remain selected by repository. No enforcement hook or permission predicate changes.

## Validation and findings

The source resolver regression suite passed against positive and negative request shapes. Independent review identified deployment qualifiers and mixed-target requests worth testing; the route now covers explicit staging-to-production sequences, local/staging/test/QA/UAT/preview/non-production targets, production acceptance plans, and requests to make a capability work in production. The guide permits standalone delivery records as well as ticketed closeout. Package and generated freshness results are recorded on the PR.

The final package build and consumer runtime tests passed across nested, flat, Claude Code and Craft Agent layouts. The source resolver suite passed. Generated-source authority, skill inventory, skill lifecycle, progressive-loading metrics and kernel budget checks are current. The progressive-loading and inline delivery suites passed on the final route revision.

## Independent review

The independent reviewer accepted the staged source and generated delta (excluding this review record) at SHA-256 `21ae3c2880d1561f8a4eb71e72ec2bd5dc5a4f8aeecd1ea882e118eaae376b77`. Fresh CLI probes of every packaged layout accepted the production delivery positives and rejected the unrelated or nonproduction negatives. The reviewer verified the installed skill's scope, authorization, custody, intended behavior, persistence and ticketed closure guidance. No material finding remains. No deployment or production mutation was exercised.

## Scope measurement follow-up

Hosted progressive loading stopped at a stale measured-content assertion. The conditional merge guidance added 280 source characters; the conditional close-ticket guidance added 372. The over-budget fixture includes merge, and the rejected-rule-close fixture includes close-ticket. Replayed source and both packaged layouts retain the same selection states, capabilities, paths and item counts. The trusted scope generators refresh only their measured characters and estimated tokens; the over-budget fixture remains rejected under the existing limits. No resolver, fixture prompt, expected state or cap changed.

The independent reviewer verified the staged two-file measurement delta at SHA-256 `4061904afea493851ad3a70aa99f2527340d992d0b078a64fe801ca2acc46ccc`, including semantic equality of both fixture collections after removing the measurement fields.

Both maintained scope suites and generator checks passed. The remaining progressive-loading job steps passed on the refreshed receipts, including source routing, billing diagnostics, mount checks, packaged consumers, hook and inline delivery tests, metrics, flat layout and hook validation. Hook validation used Python 3.12, matching hosted CI.

## Promotion routing follow-up

The review of promotion #1885 identified command-review-only selection, a nonproduction target expressed with `into`, and missing production actions after staging verification or plan inspection. Replaying the prior manifest reproduced all four prompt cases. The follow-up scopes its changes to the production acceptance route and extends its existing independent-action matching to preserve genuine later deployment requests. The route now also handles check and verify requests about the deployment artifact, generic later deployment requests and explicit later capability verification. Scope and negation exclusions remain in effect. No resolver code, skill body, project overlay or selection limit changes.

The independent reviewer accepted the staged source/test delta at SHA-256 `37a078c5b7317c799b0469f47b1882bf4682e1084d1d3b153a126b3cb7862d16`. Independent positive and negative prompt probes, including later deployment and artifact-only requests, passed. The reviewer confirmed byte-identical resolver code and no global clause processing change.

Fresh independent CLI probes of all four generated package layouts confirmed the corrected deployment and artifact-review behavior. The final source resolver and packaged consumer tests, package build, progressive-loading and inline delivery suites, and generated freshness checks passed.

The maintained language and data scope suites and canonical generator checks also passed with their existing fixture receipts; no measurement update was required.
