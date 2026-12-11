# Deployment identity: root cause and repair

## Observed failure

The local `my-workspace` deploy receipt names commit
`d7299ab84fa5e208ed6087cc548ef07d2440579d`, tagged `v3.5.131`, while its
generated enforcement manifests report `3.5.82`. The source files are the
intended release; the version label is wrong.

ElectInfo is a separate consumer path. Its active deployment receipt names
ElectInfo project commit `f6cb4ba8827e6959f666b23004beb3b0c76ca47e`; its
embedded Core source is `53a2c02ad38f7bb511c1918860a31a9fe22f5b78`, documented
by the project as Core `v3.5.122`. Its vendored `VERSION` and active manifest
still say `3.5.82`. The upstream exact-main deployment fix below does not by
itself update this composed consumer. ElectInfo needs a separate change to
carry the qualified Core release version alongside its source commit through
the project build and hook publication.

## Why it happened

The release workflow resolves and writes the next `VERSION` only in its runner
workspace so protected `main` remains unchanged. The normal exact-main deployer
then builds from a private Git-object snapshot with tags deliberately omitted.
`bin/build.py` used only the `VERSION` file, so it could not see the exact
release tag and stamped the old baseline version. The deploy verifier correctly
proved copied bytes and commit identity, but no regression test asserted that an
exact tagged deployment reports the tag's version. ElectInfo's consumer builder
also reads the imported `vendor/siege/VERSION`; its source/flat import metadata
records the exact Core commit but omits the corresponding release version, so
the consumer cannot reproduce the version without a separate version pin.

The drift checker is intentionally scoped to hook files and deploy-stamp
identity. It is not a complete release-version check. Treating its clean result
as proof of version correctness would exceed its contract.

## Repair

When building a release commit, resolve a unique plain SemVer tag that points
to the exact accepted Git object. Pass that verified version into the private
snapshot build, which has no tags. Builds with no exact release tag continue to
use `VERSION`. An exact-tag deployment fixture asserts that both the generated
enforcement manifest and build provenance record contain the tag version and
exact source commit.

## Follow-through

- Build validation must pass before a change is merged.
- Local and remote installs must use the same artifact and record its source
  commit plus artifact hash.
- Verify the root and hook enforcement manifests report the release version
  and exact source commit after installation.
- In ElectInfo, carry the upstream `release_version` field only with the
  qualified Core source commit; regenerate and verify its composed
  enforcement manifests without treating legacy `VERSION` as release evidence.
- Keep file-install evidence separate from a live Craft callback canary.
