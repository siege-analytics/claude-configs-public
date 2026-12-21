#!/usr/bin/env bash
# Single-command install for claude-configs-public.
#
# Detects Craft Agent workspaces and deploys the flat layout, rules bundle,
# and hook settings automatically. Falls back to direct-clone mode for
# Claude Code CLI when no Craft Agent is found.
#
# Usage:
#   bash bin/install.sh                         # auto-detect CA, default workspace
#   bash bin/install.sh --workspace my-workspace  # explicit workspace slug
#   bash bin/install.sh --workspace my-workspace --include-global-preferences
#   bash bin/install.sh --no-craft-agent        # skip CA detection, direct-clone only
#
# Run from the repo root (the directory containing bin/, skills/, hooks/).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CA_ROOT="$HOME/.craft-agent/workspaces"
WORKSPACE_SLUG=""
FORCE_NO_CA=false
CODEX_HOME_TARGET=""
CLAUDE_HOME_TARGET=""
INCLUDE_GLOBAL_PREFERENCES=false

usage() {
    cat <<'USAGE'
Usage: bash bin/install.sh [options]

Options:
  --workspace <slug>   Craft Agent workspace slug (default: auto-detect or my-workspace)
  --no-craft-agent     Skip CA detection; direct-clone mode only
  --codex-home <path>  Install native Codex skills and AGENTS.md into this absolute home
  --claude-home <path> Install native Claude skills and CLAUDE.md into this absolute home
  --include-global-preferences
                       Also update user-wide Craft preferences (default: unchanged)
  -h, --help           Show this help

Modes:
  Craft Agent detected:  build flat + bundle, deploy to workspace, install hooks
  No Craft Agent:        build both layouts, install hooks to .claude/settings.local.json
USAGE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --workspace)
            if [[ -z "${2:-}" ]]; then
                echo "ERROR: --workspace requires a slug" >&2
                exit 2
            fi
            WORKSPACE_SLUG="$2"
            shift 2
            ;;
        --no-craft-agent)
            FORCE_NO_CA=true
            shift
            ;;
        --codex-home)
            if [[ -z "${2:-}" ]]; then
                echo "ERROR: --codex-home requires an explicit absolute path" >&2
                exit 2
            fi
            CODEX_HOME_TARGET="$2"
            shift 2
            ;;
        --claude-home)
            if [[ -z "${2:-}" ]]; then
                echo "ERROR: --claude-home requires an explicit absolute path" >&2
                exit 2
            fi
            CLAUDE_HOME_TARGET="$2"
            shift 2
            ;;
        --include-global-preferences)
            INCLUDE_GLOBAL_PREFERENCES=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "ERROR: unknown arg: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -n "$CODEX_HOME_TARGET" && -n "$CLAUDE_HOME_TARGET" ]]; then
    echo "ERROR: select one native installation target" >&2
    exit 2
fi
if { [[ -n "$CODEX_HOME_TARGET" ]] || [[ -n "$CLAUDE_HOME_TARGET" ]]; } && { [[ -n "$WORKSPACE_SLUG" ]] || [[ "$FORCE_NO_CA" == true ]] || [[ "$INCLUDE_GLOBAL_PREFERENCES" == true ]]; }; then
    if [[ -n "$CODEX_HOME_TARGET" ]]; then
        echo "ERROR: --codex-home is a separate installation target" >&2
    else
        echo "ERROR: --claude-home is a separate installation target" >&2
    fi
    exit 2
fi

# -- Prerequisites --

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is required but not found in PATH" >&2
    exit 1
fi

# The build validates packaged frontmatter with pinned PyYAML. Keep the host
# Python environment untouched: if the dependency is missing, bootstrap it in
# a temporary venv and use that interpreter for the entire install. The pinned
# requirements file includes hashes, so this remains a reproducible, one-command
# setup without turning the installer into a system-level package manager.
VALIDATION_ENV=""
UV_BIN=""
if command -v uv >/dev/null 2>&1; then
    UV_BIN=$(command -v uv)
elif [[ -x /app/resources/bin/uv ]]; then
    # Craft Agents bundles uv in its application resources, but does not put
    # that directory on the container's default PATH.
    UV_BIN=/app/resources/bin/uv
fi
cleanup_validation_env() {
    if [[ -n "$VALIDATION_ENV" && -d "$VALIDATION_ENV" ]]; then
        rm -rf "$VALIDATION_ENV"
    fi
}
trap cleanup_validation_env EXIT

if ! DEPENDENCY_STATUS=$(python3 "$REPO_ROOT/bin/frontmatter_validation.py" --check-dependency 2>&1); then
    if [[ ! -f "$REPO_ROOT/requirements-validation.txt" ]]; then
        echo "ERROR: PyYAML is required for frontmatter validation: $DEPENDENCY_STATUS" >&2
        echo "  Pinned requirements file is missing: $REPO_ROOT/requirements-validation.txt" >&2
        echo "  Supported interpreter: CPython 3.12 (the CI-validated version; 3.9+ is compatible) as python3 on PATH," >&2
        echo "  with the pinned requirement installed:" >&2
        echo "    python3 -m pip install --require-hashes -r \"$REPO_ROOT/requirements-validation.txt\"" >&2
        exit 1
    fi
    echo "Pinned validation dependency missing or mismatched; preparing a temporary environment."
    if ! VALIDATION_ENV=$(mktemp -d "${TMPDIR:-/tmp}/claude-configs-install.XXXXXX"); then
        echo "ERROR: unable to create a temporary validation environment." >&2
        exit 1
    fi

    if python3 -m venv "$VALIDATION_ENV"; then
        if ! "$VALIDATION_ENV/bin/python3" -m pip install --disable-pip-version-check \
            --require-hashes -r "$REPO_ROOT/requirements-validation.txt"; then
            echo "ERROR: unable to install the pinned validation dependencies with pip." >&2
            exit 1
        fi
    elif [[ -n "$UV_BIN" ]]; then
        echo "Python venv support is unavailable; bootstrapping the temporary environment with uv."
        if ! "$UV_BIN" venv --clear --python "$(command -v python3)" "$VALIDATION_ENV"; then
            echo "ERROR: unable to create a temporary validation environment with uv." >&2
            echo "  Original dependency check: $DEPENDENCY_STATUS" >&2
            exit 1
        fi
        if ! "$UV_BIN" pip install --python "$VALIDATION_ENV/bin/python3" --require-hashes \
            -r "$REPO_ROOT/requirements-validation.txt"; then
            echo "ERROR: unable to install the pinned validation dependencies with uv." >&2
            exit 1
        fi
    else
        echo "ERROR: python3 venv support or uv (on PATH or bundled with Craft Agents) is required to bootstrap pinned dependencies." >&2
        echo "  Original dependency check: $DEPENDENCY_STATUS" >&2
        echo "  Install the platform's Python venv package or add uv to PATH, then rerun this installer." >&2
        exit 1
    fi

    export PATH="$VALIDATION_ENV/bin:$PATH"
    if ! DEPENDENCY_STATUS=$(python3 "$REPO_ROOT/bin/frontmatter_validation.py" --check-dependency 2>&1); then
        echo "ERROR: dependency bootstrap did not provide the required validator: $DEPENDENCY_STATUS" >&2
        exit 1
    fi
fi

if [[ ! -f "$REPO_ROOT/bin/build.py" ]]; then
    echo "ERROR: bin/build.py not found. Run from the repo root." >&2
    exit 1
fi

# -- Detect Craft Agent --

detect_craft_agent() {
    if [[ "$FORCE_NO_CA" == "true" ]]; then
        return 1
    fi
    if [[ ! -d "$CA_ROOT" ]]; then
        return 1
    fi

    local workspaces=()
    for ws_dir in "$CA_ROOT"/*/; do
        [[ -d "$ws_dir" ]] || continue
        local slug
        slug="$(basename "$ws_dir")"
        workspaces+=("$slug")
    done

    if [[ ${#workspaces[@]} -eq 0 ]]; then
        return 1
    fi

    if [[ -n "$WORKSPACE_SLUG" ]]; then
        if [[ ! -d "$CA_ROOT/$WORKSPACE_SLUG" ]]; then
            echo "ERROR: workspace '$WORKSPACE_SLUG' not found at $CA_ROOT/$WORKSPACE_SLUG" >&2
            echo "Available workspaces: ${workspaces[*]}" >&2
            exit 1
        fi
        return 0
    fi

    if [[ ${#workspaces[@]} -eq 1 ]]; then
        WORKSPACE_SLUG="${workspaces[0]}"
        return 0
    fi

    # Multiple workspaces -- check for my-workspace default
    for ws in "${workspaces[@]}"; do
        if [[ "$ws" == "my-workspace" ]]; then
            WORKSPACE_SLUG="my-workspace"
            echo "Multiple workspaces found; defaulting to 'my-workspace'."
            echo "Use --workspace <slug> to target a different one."
            echo "Available: ${workspaces[*]}"
            echo
            return 0
        fi
    done

    echo "Multiple workspaces found but no 'my-workspace' default:" >&2
    echo "  ${workspaces[*]}" >&2
    echo "Use --workspace <slug> to specify which one." >&2
    exit 1
}

# -- Optional user-wide Craft preferences --

install_global_preferences() {
    if [[ "$INCLUDE_GLOBAL_PREFERENCES" == "true" ]]; then
        echo "--- Installing cross-provider Craft preference (user-wide) ---"
        python3 "$REPO_ROOT/bin/install-craft-preferences.py" --apply
        python3 "$REPO_ROOT/bin/install-craft-preferences.py" --check
    else
        echo "--- Leaving user-wide Craft preferences unchanged ---"
        echo "Use --include-global-preferences to opt in to this shared setting."
    fi
    echo
}

# -- Install: Craft Agent mode --

install_craft_agent() {
    local ws_path="$CA_ROOT/$WORKSPACE_SLUG"
    local settings_file="$ws_path/.claude/craft-settings.json"
    local router_installer="$REPO_ROOT/bin/install-craft-hook-router.py"
    if [[ ! -f "$router_installer" ]]; then
        echo "ERROR: required Craft hook router installer missing: $router_installer" >&2
        return 1
    fi
    echo "=== Craft Agent install ==="
    echo "Workspace: $WORKSPACE_SLUG ($ws_path)"
    echo

    # Build flat layout + rules bundle and deploy to workspace
    echo "--- Building and deploying ---"
    python3 "$REPO_ROOT/bin/build.py" --layout flat --deploy --craft-workspace "$ws_path"
    echo

    # Install hooks settings
    echo "--- Installing hook settings ---"
    bash "$REPO_ROOT/bin/install-hooks.sh" \
        --workspace "$ws_path" \
        --hooks-root "$ws_path" \
        --target-file "$settings_file"
    echo

    # Merge the blocking wrapper after the base hook settings. Both operations
    # preserve unrelated project settings; neither establishes live host
    # invocation by itself. Standing-order prompt automations are opt-in;
    # auto-registering them can spawn recurring watchdog/audit sessions.
    echo "--- Wiring enforcement (blocking gate; standing-order automations are opt-in) ---"
    python3 "$REPO_ROOT/bin/wire-enforcement.py" --workspace "$ws_path" --settings-file "$settings_file"
    echo

    # Validate
    echo "--- Validating deployment ---"
    local errors=0

    if [[ -d "$ws_path/skills" ]] && [[ -n "$(ls -A "$ws_path/skills/" 2>/dev/null)" ]]; then
        local skill_count
        skill_count="$(find "$ws_path/skills" -name "SKILL.md" | wc -l | tr -d ' ')"
        echo "  [ok] skills/ deployed ($skill_count skills)"
    else
        echo "  [FAIL] skills/ is empty or missing" >&2
        errors=$((errors + 1))
    fi

    if [[ -f "$ws_path/RULES_BUNDLE.md" ]]; then
        local bundle_lines
        bundle_lines="$(wc -l < "$ws_path/RULES_BUNDLE.md" | tr -d ' ')"
        echo "  [ok] RULES_BUNDLE.md present ($bundle_lines lines)"
    else
        echo "  [FAIL] RULES_BUNDLE.md not found" >&2
        errors=$((errors + 1))
    fi

    if [[ -f "$ws_path/KERNEL.md" ]]; then
        echo "  [ok] KERNEL.md present (compact global policy)"
    else
        echo "  [FAIL] KERNEL.md not found" >&2
        errors=$((errors + 1))
    fi

    if [[ -L "$ws_path/CLAUDE.md" ]]; then
        local link_target
        link_target="$(readlink "$ws_path/CLAUDE.md")"
        if [[ "$link_target" == "KERNEL.md" ]]; then
            echo "  [ok] CLAUDE.md -> KERNEL.md (progressive auto-mount wired)"
        else
            echo "  [warn] CLAUDE.md is a symlink but points at '$link_target', not KERNEL.md"
        fi
    elif [[ -f "$ws_path/CLAUDE.md" ]]; then
        echo "  [warn] CLAUDE.md exists as a regular file (operator-owned); kernel NOT auto-mounted"
        echo "         (kernel-only verification requires exact KERNEL.md bytes; replace explicitly or rename and re-run)"
    else
        echo "  [warn] CLAUDE.md missing; kernel present but CA will not auto-inject it"
        errors=$((errors + 1))
    fi

    if [[ -f "$ws_path/RESOLVER.md" ]]; then
        echo "  [ok] RESOLVER.md present"
    else
        echo "  [FAIL] RESOLVER.md not found" >&2
        errors=$((errors + 1))
    fi

    if [[ -f "$settings_file" ]]; then
        if python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$settings_file" 2>/dev/null; then
            echo "  [ok] .claude/craft-settings.json valid JSON"
        else
            echo "  [FAIL] .claude/craft-settings.json is invalid JSON" >&2
            errors=$((errors + 1))
        fi
    else
        echo "  [FAIL] .claude/craft-settings.json not found (managed policy missing)" >&2
        errors=$((errors + 1))
    fi

    if [[ -d "$ws_path/hooks" ]]; then
        local hook_count
        hook_count="$(find "$ws_path/hooks" -name "*.sh" | wc -l | tr -d ' ')"
        echo "  [ok] hooks/ deployed ($hook_count scripts)"
    else
        echo "  [FAIL] hooks/ not found" >&2
        errors=$((errors + 1))
    fi

    local runtime_file
    for runtime_file in \
        bin/resolve-load-set.py \
        catalog/resolver-manifest.json \
        bin/review-risk.py \
        catalog/review-risk-policy.json; do
        if [[ -f "$ws_path/$runtime_file" ]]; then
            echo "  [ok] $runtime_file deployed"
        else
            echo "  [FAIL] $runtime_file not found (installed hooks are incomplete)" >&2
            errors=$((errors + 1))
        fi
    done

    # CA enforcement artifacts
    if [[ -f "$ws_path/enforcement-manifest.json" ]]; then
        local gate_count
        gate_count="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["gates"]))' "$ws_path/enforcement-manifest.json" 2>/dev/null || echo 0)"
        echo "  [ok] enforcement-manifest.json present ($gate_count gates)"
    else
        echo "  [FAIL] enforcement-manifest.json not found (CA enforcement not deployed)" >&2
        errors=$((errors + 1))
    fi

    if [[ -d "$ws_path/.githooks" ]] && [[ -f "$ws_path/.githooks/pre-push" ]]; then
        echo "  [ok] .githooks/pre-push installed"
    else
        echo "  [warn] .githooks/pre-push not found (push-time enforcement not active)"
    fi

    # Local registration and direct-hook probes are installation checks.
    # Actual backend callback delivery requires separate host-native canaries.
    echo
    echo "--- Verifying local registration and direct-hook probes ---"
    if ! bash "$REPO_ROOT/bin/verify-enforcement.sh" --target "$ws_path" --mode craft-agent --settings-file "$settings_file"; then
        errors=$((errors + 1))
    fi

    echo
    if [[ $errors -gt 0 ]]; then
        echo "Deployment completed with $errors error(s). Installation verification failed." >&2
        return 1
    fi

    # Craft preferences are user-wide and shared by workspaces, so updating
    # them is always explicit even when installing one workspace.
    install_global_preferences

    # Only verified workspace-local policy reaches the minimal global router.
    # Registration verification is separate from actual Craft callback proof.
    python3 "$router_installer" --workspace "$ws_path" --apply
    python3 "$router_installer" --workspace "$ws_path" --verify-registration
    echo "Deployment complete. Workspace '$WORKSPACE_SLUG' policy and router registered."
    echo
    echo "Progressive mount status (Craft Agent):"
    echo "  KERNEL.md        -> $ws_path/KERNEL.md (compact safety kernel)"
    echo "  RULES_BUNDLE.md  -> $ws_path/RULES_BUNDLE.md (on-demand compatibility)"
    echo "  CLAUDE.md        -> symlink to KERNEL.md (if no operator CLAUDE.md present)"
    echo
    echo "Craft's SDK child may use a per-session working directory rather than the"
    echo "workspace root. Project settings at the workspace alone do not prove delivery."
    echo "The scoped router bridges the registered workspace policy from supported"
    echo "Craft ancestry; terminal sessions outside Craft retain their own policy."
    echo "Kernel discovery and actual backend callback delivery need a live canary."
    echo
    echo "Local hook probes passed; backend callback delivery still needs live verification."
    echo "Craft 0.15.6 Pi/Codex does not dispatch these Claude settings hooks."
    echo "Native Git hook files are at: $ws_path/.githooks/"
    echo "Register each consumer with install-hooks.sh --git-repo <repo>."
    echo
    return 0
}

# -- Install: direct-clone mode --

install_direct_clone() {
    echo "=== Direct-clone install (no Craft Agent detected) ==="
    echo

    # Build both layouts
    echo "--- Building ---"
    python3 "$REPO_ROOT/bin/build.py" --layout both
    echo

    # Install hooks for direct use
    echo "--- Installing hook settings ---"
    bash "$REPO_ROOT/bin/install-hooks.sh"
    echo

    # The explicit opt-in also works in CLI-only mode; by default it remains
    # outside the scope of a direct-clone install.
    install_global_preferences

    echo "Install complete. Hooks configured for Claude Code CLI."
}

# -- Main --

if [[ -n "$CODEX_HOME_TARGET" ]]; then
    python3 "$REPO_ROOT/bin/install-codex.py" --codex-home "$CODEX_HOME_TARGET"
elif [[ -n "$CLAUDE_HOME_TARGET" ]]; then
    python3 "$REPO_ROOT/bin/install-codex.py" --claude-home "$CLAUDE_HOME_TARGET"
elif detect_craft_agent; then
    install_craft_agent
else
    install_direct_clone
fi
