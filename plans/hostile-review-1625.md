# Independent review: PR #1625 kernel contract

Date: 2026-12-10
Reviewed revision: `91124c4406799e2320f78025ca307baede0c2a85` plus the five local repair changes to `skills/KERNEL.md`, `bin/verify-enforcement.sh`, and the generated kernel catalogs.
Reviewer: separate read-only Codex sub-agent (`/root/hostile_review_1625`). Cross-provider review was not performed; the operator explicitly allowed a sub-agent review without cross-source attribution.

## Findings

- **P1 — `skills/KERNEL.md:28` (PR head):** The PR removed the specific-authority requirement for history destruction. Narrow session-history deletion could therefore evade the stated boundary. **Resolution: fixed** by explicitly restoring history destruction alongside permanent production-data and credential/access loss.
- **P1 — `skills/KERNEL.md:36` (PR head):** The PR weakened the scaffold deployment boundary by omitting the exact current remote `main` check before and after workspace installation; “exact-main deployment” alone was ambiguous. **Resolution: fixed** by requiring verification of exact current remote `main` before and after scaffold deployment, release, or workspace installation.
- No findings in the five local repair changes. Reviewer confirmed the verifier pin matches the rebuilt kernel artifact and the generated kernel metadata checks pass.

## Review scope and limits

The reviewer inspected the PR diff and the local repair read-only. This review does not claim hosted CI for the local, unpushed changes. The existing hosted PR checks were green for PR head `91124c44`; they must rerun after publication of the repair.

