# Pipeline Jobs Reference

Rundeck YAML template and nohup wrapper pattern.

## Rundeck YAML Template

```yaml
- defaultTab: output
  description: |
    One-line description.

    What this job does, what it reads, what it writes.
    Any dependencies or prerequisites.
  executionEnabled: true
  loglevel: INFO
  group: my-group
  name: MyJobName
  nodeFilterEditable: false
  nodefilters:
    dispatch:
      excludePrecedence: true
      keepgoing: false
      rankOrder: ascending
      successOnEmptyNodeFilter: false
      threadcount: '1'
    filter: 'name:my-runner.* status:running'
  nodesSelectedByDefault: true
  schedule:
    time:
      hour: '07'
      minute: '00'
      seconds: '0'
    month: '*'
    dayofmonth:
      day: '*'
    year: '*'
  scheduleEnabled: true
  options:
  - description: Show planned steps without executing
    enforced: true
    label: Dry Run
    name: dry-run
    required: false
    value: 'false'
    values:
    - 'true'
    - 'false'
    valuesListDelimiter: ','
  plugins:
    ExecutionLifecycle: {}
  sequence:
    commands:
    - description: Run the job (nohup-wrapped)
      script: |
        #!/bin/bash
        set -e

        DRY_RUN="@option.dry-run@"
        LOGFILE="/tmp/my-job-$(date +%Y%m%d-%H%M%S)-$$.log"
        LOCKFILE="/tmp/my-job.lock"

        echo "=============================================="
        echo "My Job Name"
        echo "=============================================="
        echo "Dry Run: $DRY_RUN"
        echo "Log: $LOGFILE"
        echo "=============================================="

        CMD="python3 /path/to/script.py --arg1 value1"

        if [ "$DRY_RUN" = "true" ]; then
          CMD="$CMD --dry-run"
        fi

        echo "Running: $CMD"
        echo "=============================================="

        # After a dropped connection the job keeps running, so do not start a second one.
        # The job inherits this lock and holds it until it ends.
        exec 9> "$LOCKFILE"
        flock -n 9 || { echo "Could not lock $LOCKFILE: is an earlier run still active?"; exit 3; }

        # nohup pattern: survives websocket drops
        nohup bash -c "$CMD" > "$LOGFILE" 2>&1 &
        PID=$!
        echo "Started PID $PID, logging to $LOGFILE"

        # Tail log until process finishes
        while kill -0 $PID 2>/dev/null; do
          if [ -f "$LOGFILE" ]; then
            tail -1 "$LOGFILE" 2>/dev/null || true
          fi
          sleep 10
        done

        # Capture the exit code. A bare `wait` would end the script here under `set -e`.
        EXIT_CODE=0
        wait $PID || EXIT_CODE=$?

        echo ""
        echo "=============================================="
        if [ $EXIT_CODE -eq 0 ]; then
          echo "Job completed successfully"
        else
          echo "Job FAILED (exit code: $EXIT_CODE)"
          # A missing log must not replace the job's exit code.
          tail -20 "$LOGFILE" || true
        fi
        echo "=============================================="

        exit $EXIT_CODE
    keepgoing: false
    strategy: node-first
```

## nohup Wrapper Explained

The Rundeck K8s executor websocket drops after ~7 minutes. Without nohup, a long-running job dies when the connection drops. The pattern:

1. **`nohup bash -c "$CMD" > "$LOGFILE" 2>&1 &`** -- starts the job in the background, immune to hangup signals, logging to a file
2. **`flock -n 9`** -- takes a lock that the job inherits. A new run exits 3 while an earlier one is still active
3. **`while kill -0 $PID`** -- polls until the process finishes, tailing the log for Rundeck output
4. **`EXIT_CODE=0; wait $PID || EXIT_CODE=$?`** -- captures the exit code, including a failure, without ending the script early under `set -e`
5. **`exit $EXIT_CODE`** -- propagates the exit code to Rundeck

If Rundeck disconnects during step 3, the process continues via nohup. The log file persists on the pod.

Stopping the wrapper does not stop the job; kill the PID shown in the job output and any child processes, such as a running load command. If the wrapper is killed, Rundeck does not receive the job's exit code; read the log.

The runner needs `flock`; without it, the job does not start. The lock works within one pod or machine. Do not delete the lock file while a job runs.

## Fetch Script Template

With `--check-only` the script exits 0 for new data, 1 for none and 2 for any failure, so a source outage is never read as "no updates".

Pass the same source, output directory and load command to the check and to the run; they identify the job. Give each job its own output directory, because two sources with the same file name would overwrite each other. Have the scheduler prevent overlapping runs of one job.

- Keep credentials out of the source URL: error messages from `requests`, and the `-v` log, can include it.
- The load command must already know where the file is; the script does not pass it the path.
- The check compares only the source's `Last-Modified` header with the last successful run. It does not notice content that changed under the same date, or that a downloaded file was later deleted; remove the state file to fetch again.
- The check opens the download and closes it after reading the headers.
- A source that sends neither a length nor chunks gives no sign that a download ended early; check the file before loading it.
- A response sent with `Content-Encoding` is saved decompressed, whatever its file name.
- A killed run can leave a hidden `.*.partial` file. Delete those when no run is active.

```python
#!/usr/bin/env python3
"""Check [source] for new data and download if available.

Reads from: [HTTP(S) source URL]
Writes to:  [local path]
Schedule:   [frequency]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shlex
import sys
import uuid
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    import requests

logger = logging.getLogger(__name__)


def job_key(source: str, output_dir: Path, load_command: str | None) -> str:
    """Identify this job, so its state never answers for a different one.

    The load command is part of the key: a fetch-only run does not count as
    done for a run that also loads. Hashing keeps any URL credentials out of
    the state file.
    """
    parts = json.dumps([source, str(output_dir.resolve()), load_command])
    return hashlib.sha256(parts.encode()).hexdigest()


def read_state(state_file: Path) -> dict:
    """Return the saved record, or an empty one if it is missing or unreadable."""
    if not state_file.exists():
        return {}
    try:
        state = json.loads(state_file.read_text())
    except ValueError:
        state = None
    if not isinstance(state, dict):
        logger.warning("Ignoring unreadable state file %s", state_file)
        return {}
    return state


def open_source(source: str) -> requests.Response:
    """Request the source without reading its body yet; close the result after use.

    One request serves the check and the download, so the recorded version always
    belongs to the saved file and the source does not need to support HEAD.
    """
    import requests  # Here, so that a missing library exits 2 and not 1 ("no updates").

    resp = requests.get(source, stream=True, timeout=300)
    resp.raise_for_status()
    if resp.status_code != 200:  # Such as 204, or a redirect without a target: no file to save.
        raise ValueError(f"Expected status 200, got {resp.status_code}")
    # urllib3 1.x would otherwise accept a body that ends early.
    resp.raw.enforce_content_length = True
    return resp


def has_changed(version: str, state_file: Path, key: str) -> bool:
    """Compare Last-Modified with the value saved after this job's last successful run.

    A source without the header always counts as changed.
    """
    if version and read_state(state_file) == {"job": key, "version": version}:
        logger.info("No new data (Last-Modified: %s)", version)
        return False
    logger.info("New data available (Last-Modified: %s)", version)
    return True


def save(resp: requests.Response, source: str, output_dir: Path) -> Path:
    """Write the response body to the output directory."""
    url = urlsplit(source)
    filename = url.path.rsplit("/", 1)[-1]
    if filename in ("", ".", ".."):
        raise ValueError("The source URL must end in a file name")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename

    # Log the host and path only: the full URL can carry credentials or a signature.
    logger.info("Downloading %s%s to %s", url.hostname, url.path, output_path)

    # Write under a unique name and rename only when complete, so a dropped connection
    # leaves no partial file and no other download is overwritten on the way.
    partial = output_dir / f".{uuid.uuid4().hex}.partial"
    try:
        with open(partial, "xb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        partial.replace(output_path)
    finally:
        partial.unlink(missing_ok=True)

    logger.info("Downloaded %d bytes", output_path.stat().st_size)
    return output_path


def load(file_path: Path, command: str) -> None:
    """Call a Django management command to load the data."""
    import subprocess

    logger.info("Loading via: python manage.py %s", command)
    subprocess.run(
        [sys.executable, "manage.py"] + shlex.split(command),
        check=True,
    )


def update_state(state_file: Path, key: str, version: str) -> None:
    """Record the source version this job has finished with."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"job": key, "version": version}))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output-dir", type=Path, required=True, help="One directory per job")
    parser.add_argument("--state-file", type=Path, help="Default: one file per job under /tmp")
    parser.add_argument("--load-command", help="Django management command to run after download")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        key = job_key(args.source, args.output_dir, args.load_command)
        state_file = args.state_file or Path(f"/tmp/fetch-state-{key[:16]}.json")

        with open_source(args.source) as resp:
            version = resp.headers.get("Last-Modified", "")
            changed = has_changed(version, state_file, key)

            if args.check_only:
                return 0 if changed else 1

            if not changed:
                logger.info("No updates -- nothing to do")
                return 0

            if args.dry_run:
                logger.info("DRY RUN: would fetch into %s", args.output_dir)
                return 0

            # Forget the old version first, so that no failure below can leave it looking current.
            state_file.unlink(missing_ok=True)
            file_path = save(resp, args.source, args.output_dir)

        if args.load_command:
            load(file_path, args.load_command)

        # Save the version last, so a failed fetch or load is retried.
        update_state(state_file, key, version)
        logger.info("Done")
        return 0
    except Exception:
        logger.exception("Job failed")
        return 2


if __name__ == "__main__":
    sys.exit(main())
```
