---
name: runtime-context
description: "Identify the active AI/provider separately from its host (Craft Agents, native CLI, or another runtime), then adapt only to observed capabilities. Load when runtime identity affects behavior, tools, hooks, session handling, provider limits, or model handoff."
allowed-tools: Read Grep Glob Bash
tier: on-demand
owner: siege-analytics
status: active
last-reviewed: "2026-12-11"
verification: bin/_test/resolve_load_set_test.py
---

# Runtime Context

Use this guide only when the task depends on which AI/provider or host is active. Do not run probes on every turn: read the runtime metadata already supplied, then inspect one authoritative host signal only if the distinction changes the next action.

## Keep four facts separate

Report or reason about these independently:

1. **Model:** the exact model identifier serving this turn, if exposed.
2. **Provider/connection:** the selected provider connection and protocol, if exposed. A custom endpoint or gateway may conceal the upstream model.
3. **Host/orchestrator:** Craft Agents, a native CLI, an API client, or unknown.
4. **Capabilities:** the tools, hooks, context controls, session controls, provider status, and scheduling features that this exact host/backend/version actually supports.

Knowing one does not prove the others. Craft can host different backends; a Claude-compatible SDK, connection label, or environment marker does not prove the actual upstream model. Tool availability proves only that the listed tool can be called, not which model is behind it.

An installed or running Craft Agents app does not make a CLI Codex session a Craft session, and it does not grant that session Craft's agent-scoped controls. Use session operations only when the current runtime exposes them through a supported tool or documented operator API; do not inherit a capability from another session, a screenshot, or the app's presence on the machine.

## Establish identity with evidence

Prefer, in order: explicit system/runtime declaration; the host's current session metadata or supported status control; an exact host process/workspace signal corroborated by the host; then mark the field **unknown**. Use only the smallest check needed. Workspace names, transcript wording, model dropdown contents, `CLAUDE_*`/`CRAFT_*` variable names by themselves, and an agent's self-description are clues, not proof.

For remote Craft workspaces, bind provider and auth checks to the selected profile's `remoteServer.url` and `remoteWorkspaceId`. Use that profile's credential only to authenticate; never print, inspect, or compare credential contents. A container-local RPC or config is a different candidate instance until its endpoint and workspace identity match. If authentication fails, report that result and continue through the configured endpoint or independent work. A server-version difference matters only when a required capability depends on that version.

When using Craft's UI, its session status bar reports the current model and workspace. A Craft session keeps its selected connection after the first message, so a workspace/global default is not evidence of the active connection ([quickstart](https://thecraftagents.com/docs/getting-started/quickstart/), [connection resolution](https://thecraftagents.com/docs/reference/config/llm-connections/)). If that host state is not available to the agent, preserve the unknown instead of asking for routine confirmation.

When creating a Craft session, select the provider connection independently from
the model and pass its configured slug as `llmConnection` alongside `model`.
A model ID alone does not switch the connection from the workspace default.
Verify both values in the new session before sending costly or consequential
work. Do not put credentials in prompts. If a session was created on the wrong
connection, create a fresh session with the correct connection selected at
creation;
do not assume a later model change repaired its creation-time binding.

Do not print environment dumps, credentials, API keys, or private provider state while identifying a runtime. If identity is not exposed, say so plainly and proceed using the current tool contract and portable instructions; do not ask the operator to identify it unless that fact is a genuine acceptance dependency.

## Adapt behavior to verified capabilities

- Treat safety, scope, user intent, and completion criteria as provider-independent. A model switch never grants new authority or revokes an existing grant.
- Use provider-specific syntax, context controls, hooks, scheduling, and quota claims only when documented or observed for the exact host/backend/version. A registration or configuration file is not proof that the host delivered a callback.
- Before setting a session working directory or running a hook/command, verify that the path exists in the actual execution container. A host checkout may not be mounted in a Craft session; a missing working directory can surface as `ENOENT` for `/bin/sh`. Check both the working directory and executable before changing hook settings or blaming the runner.
- Match cognition to work when selecting an already-configured model: reserve stronger reasoning for architecture, planning, and independent review; use the least costly capable model for bounded execution. Base this on known model capability and cost, not brand prestige. Do not switch providers, create a child session, or change credentials unless the host exposes that route and it advances an acceptance criterion.
- When a feature is unavailable or unverified, use the least costly supported alternative that preserves the task's acceptance criteria. Do not repeatedly probe, poll, respawn, or create LLM automation to compensate for missing host support.
- Respect the actual model's declared limitations and tool schema. Do not assume another model's tools, memory, context window, account state, or behavior.
- For provider limits, use structured host/provider status and retry metadata. Do not infer exhaustion from a model label or a failed unrelated request; continue provider-independent work.
- If the host is Craft Agents, use its workspace/session boundary and Craft-specific settings only when host identity is established. Keep native CLI settings in their own documented locations. If the host is not Craft, do not invoke Craft-only assumptions. If host identity is unknown, follow the active tool/runtime contract without rewriting configuration.

## Keep the result compact

When relevant, record a short tuple such as `model: unknown; connection: Codex OAuth, session metadata; host: Craft Agents 0.x, observed from <signal>; hooks: prompt delivery verified, tool delivery unverified`. Include only facts needed for the decision. Do not persist guesses as workspace memory or repeat this diagnosis in every handoff.
