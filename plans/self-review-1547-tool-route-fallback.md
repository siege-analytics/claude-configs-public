# Self review for #1547 tool-route fallback

## Trigger and observed evidence

The operator authorized workspace repair and named the Craft window to use. A
CUA discovery call returned no apps and the native pipe failed. I generalized
that result to Craft access, ended with a partial status report, and only
resumed when the operator corrected me. During the resumed turn, shell, GitHub,
and SSH reads remained available. Craft processes were running. This was a
failed UI route, not proof that Craft or the mission was unavailable.

The currently installed `drive-while-away` skill in Codex, Agents, and My
Workspace has SHA-256 `52952e2d9741eb36e102a9d622c60a67b251580571bffa44a9e216dd249273ee`.
The version on `develop` has SHA-256
`201c31c738b4bf2e985055abd7c6bacd070b572cab0038a6374f22bfd17069b5` and includes
the direct same-turn challenge instruction. ElectInfo's workspace-level copy
also matches the older hash. PR #1753 added the stronger instruction to
`develop`, but `main` and installed workspaces have not received it.

## Diagnosis

The false stop had two contributing conditions: deployed skill drift omitted a
specific response-boundary reminder, and I treated a narrow UI discovery error
as a broad capability failure despite other tools and the operator's named
window. The general autonomy rule already says a UI failure blocks only that
action, so adding another general rule would duplicate policy. A scoped
fallback instruction and a behavioral case for this exact inference are the
smallest useful correction. This is behavioral evidence, not proof that wording
alone can prevent future failures.

## Change and verification

The skill now scopes UI discovery, binding, and launch failures to that route,
tries a named window or one documented alternative, and keeps other eligible
work moving. The existing status-interruption evaluation now has a scenario
where UI discovery fails but another authorized path remains.

- `python3 bin/build.py`: passed; generated both layouts and Craft enforcement artifacts.
- `python3 bin/build.py --check`: passed.
- `python3 bin/generated-source-authority.py --check`: current.
- `python3 bin/skill-inventory.py --check`: current.
- `python3 bin/_test/skill_inventory_test.py`: passed.
- `python3 bin/_test/resolve_load_set_test.py`: passed.
- `git diff --check`: passed.

The workspace hierarchy has not yet been changed; native Craft UI control was
not reachable through this Codex tool session. Do not claim the installed
workspace has been repaired by this source change. Promotion of #1753 and this
follow-up through `develop` to `main` is still required before exact-main
deployment.
