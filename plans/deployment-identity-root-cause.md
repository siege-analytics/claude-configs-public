# Deployment identity: root cause and repair

## Observed failure

The release-tagged source commit `d7299ab84fa5e208ed6087cc548ef07d2440579d`
is tagged `v3.5.131`. Two inspected Craft installations have a deploy receipt
for that full commit and a verified artifact byte set, but their generated
enforcement manifests report version `3.5.82`. The source files are the
intended release; the version label is wrong.

## Why it happened

The release workflow resolves and writes the next `VERSION` only in its runner
workspace so protected `main` remains unchanged. The normal exact-main deployer
then builds from a private Git-object snapshot with tags deliberately omitted.
`bin/build.py` used only the `VERSION` file, so it could not see the exact
release tag and stamped the old baseline version. The deploy verifier correctly
proved copied bytes and commit identity, but no regression test asserted that an
exact tagged deployment reports the tag's version.

The drift checker is intentionally scoped to hook files and deploy-stamp
identity. It is not a complete release-version check. Treating its clean result
as proof of version correctness would exceed its contract.

## Repair

When building a release commit, resolve a unique plain SemVer tag that points
to the exact accepted Git object. Pass that verified version into the private
snapshot build, which has no tags. Builds with no exact release tag continue to
use `VERSION`. An exact-tag deployment fixture asserts that the generated
enforcement manifest contains the tag version.

## Follow-through

- Build validation must pass before a change is merged.
- Local and remote installs must use the same artifact and record its source
  commit plus artifact hash.
- Verify the root and hook enforcement manifests report the release version
  and exact source commit after installation.
- Keep file-install evidence separate from a live Craft callback canary.
