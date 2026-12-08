---
ticket_refs:
  - siege-analytics/claude-configs-public#1315
---

# Self-review: Storeminder-inspired hub execution

## Assumptions

Goal source: siege-analytics/claude-configs-public#1315 and the user's request to make configs behave more like Storeminder hubs through enforcement.

Storeminder Hub 3 showed useful task ownership, selective delegation, shared-resource coordination, and milestone reporting. Its very large session history is not a cost pattern to copy. Existing config source already defines one outcome owner and makes TC/WC/DT optional. The Documents and Branding Hub supplied a matching local failure: it waited on operator input after a blocked read-only check and an inventory handoff instead of advancing the safe next step or identifying a real owner decision.

The change keeps the optional role hierarchy and establishes one maintained Core rule requiring assigned hubs to drive work through acceptance, integrate results and coordinate costly shared operations. Hook and spawn-cap behavior are outside this ticket and remain unchanged.

## Validation

- `/tmp/claude-configs-validation/bin/python bin/build.py`: completed successfully; generated flat/nested and consumer bundles.
- `/tmp/claude-configs-validation/bin/python bin/skill-inventory.py`: completed successfully.
- `/tmp/claude-configs-validation/bin/python bin/generated-source-authority.py`: updated the generated authority catalog.
- `python3 bin/progressive-loading-metrics.py`: regenerated the bundle-size metric after the rule change.
- `bash skills/detect-ai-fingerprints/scan.sh --working`: clean.
- `git diff --check`: passed.
- Tests were not run; this change is instructional and does not modify runtime hooks.

## Findings

The hub's read-only TLS check was blocked by the installed mutation gate because the shell shape was not recognized as read-only. The session then considered mislabeling task status and asked the operator for routine authorization. That gate failure is a separate follow-up, not changed here. Respawned Branding files were also lost when predecessors were retired before successor data was copied; the owning lifecycle rule needs to prevent that independently.

## Independent review

A read-only reviewer inspected the updated branch. It found the coverage and `RULES.md` references aligned after correction, and recommended keeping this change limited to the one maintained Core rule in #1315.
