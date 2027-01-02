---
description: What a release must tell its users and how it is checked - breaking changes, skipped tests, deprecations and a real install.
---

# Writing releases

**writing-releases:1. Say what breaks.** Rejecting input that used to work, returning a different shape or removing a public name gets a `### BREAKING` entry. Compare the public surface with the last tag. Tools such as `griffe check` find signature changes, not behaviour changes.

**writing-releases:2. Do not let skipped tests pile up.** When a change adds one, say so and why in the pull request.

**writing-releases:3. A deprecation warning names its removal.** The message holds a version or date and a word such as "removed": `"X is deprecated since v3.15.0; will be removed in v3.17.0"`.

**writing-releases:4. Deprecated in the docs means a warning at run time.** A `.. deprecated::` note or `@deprecated` marker comes with `warnings.warn(..., DeprecationWarning)`. For names exported from `__init__.py`, a warning on import is enough.

**writing-releases:5. Install what you published.** After tagging, install the released artifact in a clean environment and use it once, in each form you ship. If it fails, withdraw it, fix it and release again.

**writing-releases:6. The Siege scaffold releases from `main` only** ([refusal:promotion-source]). `develop` is promoted to `main`; the exact current remote `main` is what gets published and installed. Other projects keep their own release route.
