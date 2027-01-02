---
name: pipeline-jobs
description: "Pipeline job pattern. TRIGGER: writing data pipeline scripts, Rundeck jobs, Airflow DAGs, or scheduled data processing. Python first, scheduler second."
routed-by: coding-standards
---

# Pipeline Jobs

Keep the transformation callable from the project’s normal CLI or job entry point. The scheduler passes inputs, selects the runtime and propagates the result; business logic stays out of its configuration and shell wrappers. Reuse the project’s existing Python command or Spark job. Use a Django management command when the job needs the application’s ORM.

- **Inputs and outputs.** Pass source, edition or partition, and destination explicitly. Preserve existing command and exit-code contracts. For new standalone fetch commands, use argparse with check-only and dry-run options. Keep fetching and loading independently callable. In check-only mode, return 0 for available updates, 1 for no updates and 2 or higher for failure.
- **Replay.** Make rerunning the same input safe. For a parser or writer change, run a small representative input through the actual reader and writer to a scratch target. Compare rows, amounts or fields with the expected result and an unchanged case. For a data correction, trace the affected outputs through their consumers and rebuild or reverify them against the corrected inputs.
- **Recovery.** When changing a writer or publication step, stop it after the write but before the checkpoint, retry, and compare the records, not just their count, with an uninterrupted run. When changing a parser, feed it a malformed record and a truncated input: each bad record is set aside with a reason, or publication stops. An empty input and lost rows must look different. Give a long job no deadline shorter than its measured run time, and save each step so that it can resume.
- **Operation.** Use structured logs for input, output and result. Keep sensitive rows out of logs. Schedule in UTC after upstream publication and document local-time conversions. Surface partial output or failure.

Consult the [job examples](reference.md) for standalone fetch commands and the Rundeck wrapper.

## Companion shelves

- `skills/shelves/data-and-pipelines/data-pipelines/SKILL.md` -- ingestion, scheduling, observability patterns.
- `skills/shelves/engineering-principles/clean-architecture/SKILL.md` -- separate orchestration from transformation.
