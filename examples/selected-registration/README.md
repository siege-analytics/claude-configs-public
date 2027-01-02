# Explicit selected local registration

This extends #1031's composition-only dependency for one explicit backend,
`claude-code-local`. `resolver-only` still emits composition-only, non-authorizing
output with no usable registration. A successful selected build with the new
backend emits an **unregistered** inventory; the installer must rebuild and verify
it before binding settings and native hooks to a particular local Git repository.

Run synthetic examples from a checkout; all effects stay under the supplied new
output directory:

```sh
python3 -B examples/selected-registration/run.py --case independent --output cache/registration-independent
python3 -B examples/selected-registration/run.py --case siege --output cache/registration-siege
```

Both use the existing `bin/build.py --selection` and `bin/install-hooks.sh --selected`
entrypoints. Each registration call requires `--source`, `--selection`,
`--policy-root`, `--policy-inputs`, `--policy-inputs-sha256`,
`--registration-inputs`, `--registration-inputs-sha256`, `--identity`, `--backend`,
`--hooks-root`, `--workspace`, and `--git-repo`. `--target-file` optionally names
settings inside that workspace. Only install publishes a registration. No shared or default location is selected.

The externally pinned registration definition seals the selection digest, adopted
workflow profile, policy source/pin, adapter and protected target names. Selecting
content cannot supply any of those trust anchors or adopt a workflow profile.
Required capabilities are exactly `native-git` and `settings`; unknown backends,
adapters or capabilities fail before usable output. Complete immutable component
inventories and every generated path still pass the accepted canonical-caseless
ownership guard, including equal-byte collisions and parent/file conflicts.

Installation rebuilds from independently supplied sources and compares every
package path, executable flag and byte. It then binds that verified inventory
hash, exact interpreter, repository and independent inputs in local Git config.
Settings commands carry the same binding. Runtime checks compare against this
externally registered hash and independent policy pins; no generated receipt
provides its own expected digest.
Unrelated settings, permissions, models and hooks are retained. A changed managed
command, interpreter, event, duplicate or unknown suffix is a conflict. Existing
native registrations or executable hooks are not displaced.

Publication stages settings and Git config, takes the selected-registration lock
and Git's config lock, and records the prior bytes before replacement. A pending
journal stops the newly registered settings commands, which report it without
blocking a tool; Git hooks print a note and let Git continue. Ordinary
errors restore published bytes; process interruption retains recovery information.
`bin/install-hooks.sh --selected ... --recover` restores those prior bytes after
checking that no intervening operator edit or foreign Git lock would be overwritten.
This is recoverable two-file publication, not an atomic filesystem transaction or
a power-loss durability guarantee. The tests kill the installer after each
replacement and exercise refusal, recovery and a subsequent successful install.

The independent source physically lacks `bundles/siege`, legacy skills, hooks,
examples and defaults. Its settings invoke the existing selected resolver; its
native adapter asks `effective_policy.py`/the gate contract for
protected-target decisions. Review procedure selection remains non-authorizing;
there is no implicit Siege review-trailer, ticket or branch contract. The separate
content-only probe selects a synthetic Siege skill without adopting its profile
and repeats real no-ticket/no-review commit and trunk/develop push operations.

The explicit Siege descriptor selects the retained compatibility exporter and its
complete pinned source closure. That adapter supports only the adopted
`strict-release` workflow; a different approved profile rejects before export. It uses the same selected API, installer, verifier
and outer native dispatcher. Settings add a checked dispatch wrapper around the
unchanged complete legacy payload vectors so pending publication cannot execute
them. The fixture verifies the full wrapper vectors, group metadata, full payload
vectors, all exported bytes/modes/managed paths, native inventory, seven complete
effective-policy explanations and actual allow/deny Git decisions against the
existing compatibility installer and exporter. Denied pushes leave destination refs
unchanged. A deterministic explicit `--source-date-epoch` makes the exporter
comparison cover generated timestamps as well as executable bytes.

The protected-range adapter takes explicit `--policy-root`, `--policy-inputs`,
`--policy-inputs-sha256` and its existing exact canonical identity arguments. It
uses the same evaluator and has no implicit promotion edge. The old invocation is
a named compatibility wrapper with a separately code-pinned Siege descriptor.
`--installed-pilot-receipt` remains the legacy #1003 consumer receipt contract;
it cannot substitute for selected registration verification. Provider/host
acceptance is outside this local registration API.

All registration receipts say configured/none. Evidence records actual disposable
local Git effects separately from unobserved live Claude/provider authority.
Local hooks remain operator-bypassable. These fixtures do not authorize a live
host, provider protection, release, deployment or organizational policy adoption.
