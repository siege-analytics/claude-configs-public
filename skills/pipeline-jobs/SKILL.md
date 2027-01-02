---
name: pipeline-jobs
description: "Pipeline job pattern. TRIGGER: writing data pipeline scripts, Rundeck jobs, Airflow DAGs, or scheduled data processing. Python first, scheduler second."
routed-by: coding-standards
---

# Pipeline Jobs

Keep the transformation callable from the project’s normal CLI or job entry point. Have the scheduler pass inputs, select the runtime and propagate the result. Both paths should run the same implementation. Keep business logic out of scheduler configuration and shell wrappers. Reuse the project’s existing Python command or Spark job. Use a Django management command when the job needs the application’s ORM.

- **Inputs and outputs.** Pass source, edition or partition, and destination explicitly. Keep credentials in the configured store. Preserve existing command and exit-code contracts. For new standalone fetch commands, use argparse with check-only and dry-run options. Keep fetching and loading independently callable. In check-only mode, return 0 for available updates, 1 for no updates and 2 or higher for failure. The scheduler must interpret those results correctly.
- **Replay.** Make rerunning the same input safe. Exercise the changed behavior at the cheapest level that can detect the defect. For a parser or writer change, run a small representative input through the actual reader and writer to a scratch target. Compare rows, amounts or fields with the expected result and an unchanged case. When delivering a data correction, follow the project’s definition of done. Trace the affected outputs through their consumers and rebuild or reverify them against the corrected inputs.
- **Operation.** Use structured logging for the run’s input, output and result. Keep sensitive rows out of logs. Schedule in UTC after upstream publication and document local-time conversions where relevant. Surface partial output or failure so the caller can retry safely.

Consult the [job examples](reference.md) for standalone fetch commands and the Rundeck wrapper when maintaining that scheduler. Omit AI or agent attribution in scripts, configuration, commits and docs.

## Companion shelves

For pipeline-design rationale and structural cleanliness:

- `skills/shelves/data-and-pipelines/data-pipelines/SKILL.md` -- ingestion, scheduling, observability patterns.
- `skills/shelves/engineering-principles/clean-architecture/SKILL.md` -- separate orchestration from transformation.
