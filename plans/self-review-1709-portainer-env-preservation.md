## Assumptions

Goal source: the operator's instruction to finish the Craft Agents repair and prevent recurrence.

Inspected the live `cyberpower/craft-agent/docker-compose.yml`, its entrypoint, Portainer stack state and deployment logs. Portainer's stored update request omitted the stack `Env`; the server then exited with `Server token is required`. The Portainer 2.39.x advisory confirms that Git redeploy requests overwrite saved `Env` when the field is omitted. The change applies to the existing infrastructure operations skill and does not alter runtime code.

## Test plan

- `git diff --check`: passed.
- `python3 bin/build.py --check`: passed; all gate contracts, project manifests, catalog and packaged headers validated.
- `python3 bin/build.py --layout flat --dist /tmp/claude-configs-flat-portainer-env`: passed; the generated flat `skills/ops/SKILL.md` matched the source byte-for-byte.
- Runtime recovery evidence: all 15 values from the protected CyberPower `.env` were restored without printing them. The EI container remained running with `init=true`, restart count 0 and zero zombies; all 175 session files remained present; the WebSocket endpoint returned 101 and the local Craft app reconnected over TLS.

## Findings

The manual redeploy that omitted `Env` was an avoidable operator error and caused the restart loop. The values available from the protected source were restored and the runtime recovered. No other defect was found in the six-line guidance change. Portainer's automatic poll had already applied the original Compose fix; the extra manual deploy was unnecessary.
