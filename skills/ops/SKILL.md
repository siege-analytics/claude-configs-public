---
name: infrastructure-ops
description: "Rules for safe interaction with shared infrastructure (cyberpower, K8s, Rundeck). Prevents process accumulation, server overload, and cascading failures."
user-invocable: false
paths: "**/*.sh,**/*.yaml,**/*.yml"
---

# Infrastructure Operations Skill

This skill governs interactions with shared infrastructure -- servers, clusters, and batch systems. It exists because a prior incident (2026-03-13) overloaded cyberpower to load avg 69 and filled disk to 100% due to unconstrained parallel execution. Keep safeguards proportional to the action: a bounded read-only probe is not a batch workload.

## Core Principle

**Keep work safe and moving.** Prefer established tools and bounded commands. Check resource health before starting resource-intensive work; read-only diagnostics do not require a health preflight. If one action is blocked, continue independent safe work and identify the narrowest repair for that action. Do not turn routine status narration into a prerequisite.

---

## SSH to Shared Servers

### NEVER do:
- `nohup ssh server 'long-running-command' &` -- no backgrounded long-running processes via SSH
- Multiple parallel SSH sessions to the same server
- Ad-hoc Spark/Python batch jobs via SSH -- that's what Rundeck is for
- Monitoring loops (`while true; ssh server 'ps aux'; sleep 5; done`)

### ALWAYS do:
- Keep SSH commands focused and bounded; read each result before choosing dependent follow-up work
- **Use Rundeck for batch work** -- download, parse, load, register jobs all go through Rundeck
- Check server health (`uptime` and relevant disk space) before resource-intensive work, not before a read-only connectivity or diagnostic probe
- Use only hosts in the active workspace's `.claude/ssh-host-allowlist.json`; first use falls back to the packaged `hooks/lib/ssh-host-allowlist.json` default. The operator can manage this exact-host list with a complete chat command: `/ssh-hosts list`, `/ssh-hosts add HOST`, `/ssh-hosts remove HOST`, or `/ssh-hosts replace [HOST ...]` (an empty `replace` clears it). For a mutation, invoke the matching helper at the active workspace's literal path `<workspace-root>/hooks/lib/ssh-hosts ...`; the task-mutation guard verifies it matches the most recent direct operator message for this task. Do not make the operator edit the file or repeat an already-issued command. Unknown hosts and lookalike names remain denied. This grants contact only, not unrelated changes on the host. Never add a user's host to the library's shared default list.
- Let OpenSSH use the active SSH agent and standard configured identities; it will use an available RSA key (including the default `~/.ssh/id_rsa`) when the host accepts it. Do not read, print, copy, or place private-key material in commands, transcripts, or config. Do not enable legacy SHA-1 `ssh-rsa` signatures to force a connection; use modern RSA-SHA2 when supported.

### SSH command template:
```
ssh cyberpower '<single focused command>'
```
Wait for the result. Read it. Then decide whether to run another.

## Portainer Git-backed stack updates

Treat `PUT /api/stacks/{id}/git/redeploy` as a stateful update, not a patch. Read the exact stack and its owning endpoint, then preserve the current values for the fields this endpoint accepts: `Env`, Git reference, and repository authentication. If authentication is enabled, preserve the username and auth type; Portainer 2.39.1 retains the saved password when the request leaves `RepositoryPassword` empty, so never copy it into a command or log.

Preserve type-specific fields too: send the current `Prune` value for Swarm stacks and the current `StackName` for Kubernetes stacks. Portainer 2.39.1 assigns these from the request even when omitted (`false` and an empty string, respectively). `AutoUpdate` is not part of this redeploy payload; record its current state and verify it remains unchanged afterward. Set `RepullImageAndRedeploy` only when intentionally requesting image repulls. The `endpointId` must match the stack's stored endpoint. Portainer 2.39.1 also permits a mismatched ID to re-associate a Git stack; the vendor fixed that behavior in 2.39.9 ([Portainer advisory](https://github.com/portainer/portainer/security/advisories/GHSA-7pww-qg5m-5vpv)).

Keep secret values in memory and never print them. After redeploy, verify the required environment variable names are present (without displaying values), inspect the runtime Compose configuration, check the service stays up across its restart/poll interval, and probe the application endpoint. An HTTP success from the redeploy API alone does not prove the service is healthy.

---

## Batch Job Execution

### NEVER do:
- Launch Spark jobs directly via SSH
- Run multiple heavy processes concurrently on shared servers
- Use `nohup` or `screen` or `tmux` to background jobs outside Rundeck
- Download large datasets to local disk instead of S3

### ALWAYS do:
- **Use Rundeck** for all batch jobs (Rundeck API token and project are configured)
- **One job at a time** -- wait for completion before starting the next
- **Use enterprise storage paths** -- S3 buckets, not local filesystem
- **Set `multipleExecutions: false`** in Rundeck job definitions
- **Monitor via Rundeck API** -- not ad-hoc SSH polling

---

## Process Management

### Before launching resource-intensive work on a shared server:
1. Check current load: `uptime`
2. Check disk: `df -h /`
3. If load > 2x core count OR disk > 90%, defer resource-intensive work. Continue bounded read-only diagnostics and other independent tasks.

### If something goes wrong:
1. Run ONE diagnostic command
2. Read the result completely
3. Decide on ONE corrective action
4. Execute it
5. Verify
6. Do NOT panic-fire multiple commands

---

## Local Bash / Background Tasks (Craft Agent specific)

In Craft Agent, every Bash tool call runs in background and produces a task notification.

### NEVER do:
- Launch more than 2 background tasks at once
- Try to `cat` the output file of an expired task (cascading reads)
- Fire background commands to check if other background commands finished
- React to stale task notifications from previous context windows

### ALWAYS do:
- Use the **Read tool** to read output files (not `cat` via Bash)
- If a task output expires, accept the loss and run a **fresh** command
- Say "stale" and ignore old task notifications after context compaction
- For simple checks (git status, ls, file reads), prefer Read/Glob tools over Bash

---

## Concurrency Limits

| Resource | Max Concurrent |
|----------|---------------|
| SSH sessions to cyberpower | 1 |
| Spark jobs on cyberpower | 1 (via Rundeck) |
| Background Bash tasks (local) | 2 |
| Rundeck job executions per server | 1 |

---

## Pre-flight (before resource-intensive server work)

- [ ] Do I have a clear, single purpose for this command?
- [ ] Am I using the established tool (Rundeck, fec CLI, enterprise paths)?
- [ ] Have I checked server health (load, disk) before resource-intensive work?
- [ ] Am I running only ONE command, not a batch?
- [ ] Will I wait for the result before taking the next action?

If a check fails, narrow or defer only the action it protects; continue independent safe work and state the concrete recovery step.
