# Independent review: Craft source-guide kernel contract

The independent reviewer inspected the kernel wording, validator markers, regression cases, generated kernel/catalog artifacts, and verifier digest. The initial draft had a Major flaw: Craft source guides are optional and the source folder is keyed by configured slug. The revised rule resolves both points and permits work to continue when no guide exists. The reviewer accepted the final source behavior with no remaining findings.

After that review, CI identified a stale progressive-loading metrics catalog. The catalog was regenerated from the accepted kernel and its check passed at a 7,247-character maximum injection. This generated-only update changes no source behavior; current kernel, metric, authority, and digest checks pass.
