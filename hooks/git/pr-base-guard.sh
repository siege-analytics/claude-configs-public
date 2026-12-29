#!/bin/bash
# Hook: pr-base-guard
# Enforces: skills/git-workflow/develop-guard/SKILL.md, skills/git-workflow/branch/SKILL.md
# Trigger: PreToolUse on Bash(gh pr create *)
#
# Blocks PR-creation invocations whose effective --base is a main-role
# branch (main, master, prod, ...) unless the head branch is a
# develop-role / release/* / promote/* / hotfix/* shape, or the command
# includes the --label hotfix-direct-to-main bypass.
#
# This is the local mechanical enforcement of the curation invariant
# documented in develop-guard/SKILL.md. The skill is the prose layer;
# the agent's recurring failure to consult it before `gh pr create`
# motivated this hook (siege-analytics/claude-configs-public#198).
#
# Same false-positive recovery posture as branch-guard.sh / self-review.sh:
# yield on multi-cd commands, cross-repo cd, etc. (issues #98, #101).

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"

INPUT=$(cat)
# Fast skip (#1083): exit before starting python3 when the tool payload's
# command cannot match this hook's trigger. Only taken when tool_input's first
# key is a non-empty "command" (an empty or missing command keeps the git-push
# fallback) and the command uses no JSON escape other than \n \t \r \" \\ \/
# (\u, \f, \b could hide letters or whitespace). \n \t \r become spaces, so an
# escaped newline before the trigger still counts as a boundary. Git-hook
# invocations (refs on stdin, no JSON) take the full path.
_FAST_CMDS=$(printf '%s' "$INPUT" | grep -oE '"command"[[:space:]]*:[[:space:]]*"(\\.|[^"\\])*"' 2>/dev/null || true)
# A long command takes the full path (#1098): bash substitutions slow down
# superlinearly under a UTF-8 locale, and past the hook timeout a skip check
# would let the command through. 16 KiB keeps the check in milliseconds.
_FAST_FULL=0; (( ${#_FAST_CMDS} > 16384 )) && { _FAST_FULL=1; _FAST_CMDS=""; }
_FAST_ESC="${_FAST_CMDS//'\\'/}"; _FAST_ESC="${_FAST_ESC//'\"'/}"; _FAST_ESC="${_FAST_ESC//'\/'/}"
_FAST_ESC="${_FAST_ESC//'\n'/}"; _FAST_ESC="${_FAST_ESC//'\t'/}"; _FAST_ESC="${_FAST_ESC//'\r'/}"
_FAST_CMDS="${_FAST_CMDS//'\n'/ }"; _FAST_CMDS="${_FAST_CMDS//'\t'/ }"; _FAST_CMDS="${_FAST_CMDS//'\r'/ }"
# The shell rebuilds words from quotes and backslashes (#1098): `git "add"`,
# `g\it add` and `git  add` all run git add. Match the trigger against the text
# as written and against a copy with quote and backslash characters dropped and
# blanks squeezed; skip only if neither matches. A command containing ANSI-C
# $'...' (which can spell any byte) takes the full path.
[[ "$_FAST_CMDS" == *"\$'"* ]] && _FAST_FULL=1
# A quote or backslash between two letters or digits (`pr"x"`, `x\git`) joins
# words; only the full path's quote handling decides what that runs. In the
# JSON text a shell `"` or `\` is itself escaped, hence the leading backslash.
[[ "$_FAST_CMDS" == *[[:alnum:]]\\[\"\\][[:alnum:]]* || "$_FAST_CMDS" == *[[:alnum:]]\'[[:alnum:]]* ]] && _FAST_FULL=1
_FAST_BUILT="${_FAST_CMDS//[\"\'\\]/}"
while [[ "$_FAST_BUILT" == *"  "* ]]; do _FAST_BUILT="${_FAST_BUILT//  / }"; done
_FAST_FIRST='"tool_input"[[:space:]]*:[[:space:]]*[{][[:space:]]*"command"[[:space:]]*:[[:space:]]*"[^"]'
# Keep PR/MR-group flags such as `gh pr -R owner/repo create` on the full
# argv path. The parser below distinguishes create/new from readers; a broad
# textual fast skip here would otherwise hide the route behind that flag.
_FAST_RE='(^|[^[:alnum:]])(gh.*pr|glab.*mr)([^[:alnum:]]|$)'
if [[ $_FAST_FULL == 0 && "$INPUT" =~ $_FAST_FIRST && "$_FAST_ESC" != *'\'* ]] && ! [[ "$_FAST_CMDS" =~ $_FAST_RE || "$_FAST_BUILT" =~ $_FAST_RE ]]; then exit 0; fi
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)
CWD=$(printf '%s' "$INPUT" | python3 "$EXTRACT" cwd 2>/dev/null || true)

if [[ -z "$COMMAND" ]]; then
    exit 0
fi

# Parse the actual shell words so option names assembled from adjacent quoted
# fragments are still recognized. Quoted prose remains one argv token, so a
# help string mentioning `gh pr create` cannot trigger the route guard.
# Both platforms use the develop-first rule (CCP#201), with CLI-specific flags.

# Parse the actual shell words, including adjacent quoted fragments such as
# --he"ad" (which the shell passes as --head). Route classification must use
# the same effective selector values as the CLI, not a quote-stripped text
# approximation. Long/short aliases share one semantic count.
ROUTE_PARSE=$(python3 -c 'import re,sys,os
sys.path.insert(0,os.path.abspath(sys.argv[2]))
from task_actions import shell_tokens,UnknownShape,literal_cat_heredoc,_released_read_classifier
try:
 command=literal_cat_heredoc(sys.argv[1]);
 if _released_read_classifier().finite_github_list(command) is not None: print("none"); raise SystemExit
 out=[]; quote=""; escaped=False; word_start=True; i=0
 while i<len(command):
  c=command[i]
  if escaped: out.append(c); escaped=False; word_start=False; i+=1; continue
  if c==chr(92) and quote!=chr(39): out.append(c); escaped=True; word_start=False; i+=1; continue
  if quote:
   if c==quote: quote=""
   out.append(c); i+=1; continue
  if c in (chr(39),chr(34)): quote=c; word_start=False; out.append(c); i+=1; continue
  if c=="#" and word_start:
   end=command.find("\n",i)
   if end<0: break
   out.append("\n"); word_start=True; i=end+1; continue
  out.append(c)
  word_start=c.isspace() or c in ";&|()<>"
  i+=1
 t=shell_tokens("".join(out))
except (ValueError,UnknownShape): print("invalid"); raise SystemExit
hits=[]; segment=[]; repo_env_mode="inherit"; repo_env_value=""
def inspect(seg):
 global repo_env_mode, repo_env_value
 if not seg: return
 segment_repos=[]
 pos=0
 leading_repo_assignment=False
 while pos<len(seg) and __import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*",seg[pos]):
  if seg[pos].startswith("GH_REPO="): repo_env_mode="set"; repo_env_value=seg[pos].split("=",1)[1]; leading_repo_assignment=True
  pos+=1
 if leading_repo_assignment and (pos>=len(seg) or seg[pos] not in ("gh","glab","command","time","exec","timeout","env")):
  repo_env_mode="ambiguous"; repo_env_value=""
  return
 if pos<len(seg) and seg[pos]=="export":
  for idx,x in enumerate(seg[pos+1:]):
   if x.startswith("GH_REPO="):
    repo_env_mode="set"; repo_env_value=x.split("=",1)[1]
   elif x=="-n" and pos+2<len(seg) and seg[pos+2]=="GH_REPO":
    repo_env_mode="clear"; repo_env_value=""
  return
 if pos<len(seg) and seg[pos]=="unset":
  unset_variable=True; saw_variable_option=False; reading_options=True
  for x in seg[pos+1:]:
   if reading_options and x=="--": reading_options=False; continue
   if reading_options and x.startswith("-") and x!="-":
    flags=x[1:]
    if any(flag not in "fv" for flag in flags): repo_env_mode="ambiguous"; repo_env_value=""; return
    if "v" in flags: unset_variable=True; saw_variable_option=True
    elif "f" in flags and not saw_variable_option: unset_variable=False
    continue
   if x=="GH_REPO" and unset_variable: repo_env_mode="clear"; repo_env_value=""
  return
 if pos<len(seg) and seg[pos]=="command":
  pos+=1
  if pos<len(seg) and seg[pos]=="-p": pos+=1
  if pos<len(seg) and seg[pos]=="--": pos+=1
  inspect(seg[pos:]); return
 if pos<len(seg) and seg[pos]=="time":
  pos+=1
  if pos<len(seg) and seg[pos]=="-p": pos+=1
  inspect(seg[pos:]); return
 if pos<len(seg) and seg[pos]=="exec":
  pos+=1
  while pos<len(seg) and seg[pos].startswith("-"):
   x=seg[pos]
   if __import__("re").fullmatch(r"-[cl]+",x): pos+=1; continue
   if x=="-a" and pos+1<len(seg): pos+=2; continue
   if x.startswith("-a") and len(x)>2: pos+=1; continue
   remainder=" ".join(seg[pos+1:])
   if __import__("re").search(r"(?:^|\s)(?:gh\s+.*\bpr\s+(?:create|new)|glab\s+.*\bmr\s+(?:create|new))(?:\s|$)",remainder): hits.append(("ambiguous",seg,pos))
   return
  inspect(seg[pos:]); return
 if pos<len(seg) and seg[pos]=="timeout":
  pos+=1
  while pos<len(seg) and seg[pos].startswith("-"):
   x=seg[pos]
   if x in ("-f","--foreground","-p","--preserve-status","-v","--verbose"): pos+=1; continue
   if x in ("-s","--signal","-k","--kill-after") and pos+1<len(seg): pos+=2; continue
   if x.startswith(("--signal=","--kill-after=")) or __import__("re").match(r"^-[sk].+",x): pos+=1; continue
   remainder=" ".join(seg[pos+1:])
   if __import__("re").search(r"(?:^|\s)(?:gh\s+.*\bpr\s+(?:create|new)|glab\s+.*\bmr\s+(?:create|new))(?:\s|$)",remainder): hits.append(("ambiguous",seg,pos))
   return
  if pos<len(seg) and __import__("re").fullmatch(r"[0-9]+(?:\.[0-9]+)?[smhd]?",seg[pos]): pos+=1
  inspect(seg[pos:]); return
 if pos<len(seg) and seg[pos]=="env":
  env_repo_change=False
  pos+=1
  while pos<len(seg):
   x=seg[pos]
   if __import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*",x):
    if x.startswith("GH_REPO="): repo_env_mode="set"; repo_env_value=x.split("=",1)[1]; env_repo_change=True
    pos+=1; continue
   if x in ("-i","--ignore-environment"): repo_env_mode="clear"; repo_env_value=""; env_repo_change=True; pos+=1; continue
   if x in ("-u","--unset"):
    if pos+1>=len(seg): return
    if seg[pos+1]=="GH_REPO": repo_env_mode="clear"; repo_env_value=""; env_repo_change=True
    pos+=2; continue
   if x.startswith("--unset="):
    if x.split("=",1)[1]=="GH_REPO": repo_env_mode="clear"; repo_env_value=""; env_repo_change=True
    pos+=1; continue
   if __import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*",x):
    if x.startswith("GH_REPO="): repo_env_mode="set"; repo_env_value=x.split("=",1)[1]; env_repo_change=True
    pos+=1; continue
   if x=="--": pos+=1; break
   if x.startswith("-"):
    remainder=" ".join(seg[pos+1:])
    if __import__("re").search(r"(?:^|\s)(?:gh\s+.*\bpr\s+(?:create|new)|glab\s+.*\bmr\s+(?:create|new))(?:\s|$)",remainder): hits.append(("ambiguous",seg,pos))
    return
   break
  if pos<len(seg) and seg[pos] in ("command","time","exec","timeout"):
   inspect(seg[pos:]); return
  if pos>=len(seg) or seg[pos] not in ("gh","glab"):
   if env_repo_change: repo_env_mode="ambiguous"; repo_env_value=""
   return
 if pos>=len(seg) or seg[pos] not in ("gh","glab"): return
 cli=seg[pos]; j=pos+1
 takes_value={"-R","--repo","--hostname","--config"}
 booleans={"--help","-h","--version","-v","--web"}
 expected=("pr",{"create","new"}) if cli=="gh" else ("mr",{"create","new"})
 while j<len(seg):
  x=seg[j]
  if x in ("--help","-h","--version","-v"):
   hits.append(("help",seg,j)); return
  if x in takes_value:
   if j+1>=len(seg): return
   if x in ("-R","--repo"): segment_repos.append(seg[j+1])
   j+=2; continue
  if any(x.startswith(k+"=") for k in ("--repo","--hostname","--config")) or (x.startswith("-R") and len(x)>2):
   if x.startswith("--repo="): segment_repos.append(x.split("=",1)[1])
   elif x.startswith("-R="): segment_repos.append(x[3:])
   elif x.startswith("-R") and len(x)>2: segment_repos.append(x[2:])
   j+=1; continue
  if x in booleans: j+=1; continue
  if x.startswith("-") and any(k+1<len(seg) and seg[k]==expected[0] and seg[k+1] in expected[1] for k in range(j+1,len(seg))):
   hits.append(("ambiguous",seg,j)); return
  break
 if j<len(seg) and seg[j]==expected[0]:
  j+=1
  while j<len(seg):
   x=seg[j]
   if x in ("--help","-h","--version","-v"):
    hits.append(("help",seg,j)); return
   if x in takes_value:
    if j+1>=len(seg): return
    if x in ("-R","--repo"): segment_repos.append(seg[j+1])
    j+=2; continue
   if any(x.startswith(k+"=") for k in ("--repo","--hostname","--config")) or (x.startswith("-R") and len(x)>2):
    if x.startswith("--repo="): segment_repos.append(x.split("=",1)[1])
    elif x.startswith("-R="): segment_repos.append(x[3:])
    elif x.startswith("-R") and len(x)>2: segment_repos.append(x[2:])
    j+=1; continue
   if x.startswith("-") and any(k+1<len(seg) and seg[k]==expected[0] and seg[k+1] in expected[1] for k in range(j+1,len(seg))):
    hits.append(("ambiguous",seg,j)); return
   break
  if j<len(seg) and seg[j] in expected[1]: hits.append((cli,seg,j+1,segment_repos,repo_env_mode,repo_env_value))
piped=False
and_list_open=False
and_list_before=None
for x,operator,_globs in t:
 if operator and x in (";","&&","||","|","&"):
  before=(repo_env_mode,repo_env_value)
  if x in ("&&","||") and not and_list_open:
   # Remember the environment before the entire AND-OR list. If a later
   # ampersand backgrounds it, earlier exports/unsets also ran in a subshell.
   and_list_before=before
  persist=bool(segment and x in (";","&&","||") and not piped and (segment[0] in ("export","unset") or all(__import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*",w) for w in segment)))
  inspect(segment); segment=[]
  if and_list_open and not piped and (repo_env_mode,repo_env_value)!=before:
   # Later AND-OR operands are conditional. Without executing shell commands,
   # their environment edits cannot safely select the following PR default.
   repo_env_mode,repo_env_value="ambiguous",""
  if not persist: repo_env_mode,repo_env_value=before
  if x in ("&&","||"):
   and_list_open=True
   piped=False
  elif x=="|":
   # Pipeline commands run in a subshell; following changes cannot escape it.
   piped=True
  elif x=="&":
   # The background operator applies to the whole preceding AND-OR list,
   # not just its last simple command. Restore changes since that list began.
   if and_list_open and and_list_before is not None:
    repo_env_mode,repo_env_value=and_list_before
   and_list_open=False
   and_list_before=None
   piped=False
  else:  # A semicolon completes a foreground AND-OR list.
   and_list_open=False
   and_list_before=None
   piped=False
 else: segment.append(x)
before=(repo_env_mode,repo_env_value)
inspect(segment)
if not hits: print("none"); raise SystemExit
if len(hits)!=1: print("ambiguous"); raise SystemExit
if hits[0][0] in ("ambiguous","help"):
 print(hits[0][0]); raise SystemExit
cli,segment,arg_start,segment_repos,repo_env_mode,repo_env_value=hits[0]
aliases={"--base":"base","-B":"base","--head":"head","-H":"head"} if cli=="gh" else {"--target-branch":"base","-b":"base","--source-branch":"head","-s":"head"}
value_flags={"--assignee":"assignee","-a":"assignee","--attach":"attach","--body":"body","-b":"body","--body-file":"body","-F":"body","--label":"label","-l":"label","--milestone":"milestone","-m":"milestone","--project":"project","-p":"project","--reviewer":"reviewer","-r":"reviewer","--template":"template","-T":"template","--title":"title","-t":"title","--recover":"recover","-R":"repo","--repo":"repo"} if cli=="gh" else {"--assignee":"assignee","-a":"assignee","--description":"description","-d":"description","--label":"label","-l":"label","--milestone":"milestone","-m":"milestone","--title":"title","-t":"title","--repo":"repo","-R":"repo","--head":"head_repo","-H":"head_repo"}
values={"base":[],"head":[],"repo":list(segment_repos)}; labels=[]
i=arg_start
while i<len(segment):
 x=segment[i]
 if x=="--": break
 if x in ("--help","-h"): print("help"); raise SystemExit
 matched=None; value=None
 for flag,canonical in aliases.items():
  if x==flag: matched=canonical; break
  if x.startswith(flag+"="): matched=canonical; value=x.split("=",1)[1]; break
  attached_flags=("-B","-H") if cli=="gh" else ("-b","-s")
  if flag in attached_flags and x.startswith(flag) and len(x)>len(flag): matched=canonical; value=x[len(flag):]; break
 if matched:
  if value is None:
   if i+1>=len(segment) or segment[i+1].startswith("-"): print("invalid"); raise SystemExit
   value=segment[i+1]; i+=1
  values[matched].append(value)
 elif x in value_flags:
  if i+1>=len(segment): print("invalid"); raise SystemExit
  if value_flags[x]=="label": labels.append(segment[i+1])
  if value_flags[x]=="repo": values["repo"].append(segment[i+1])
  i+=1
 elif any(x.startswith(flag+"=") for flag in value_flags):
  for flag,kind in value_flags.items():
   if x.startswith(flag+"="):
    if kind=="label": labels.append(x.split("=",1)[1])
    if kind=="repo": values["repo"].append(x.split("=",1)[1])
    break
 elif x.startswith("-R") and len(x)>2:
  values["repo"].append(x[2:])
 i+=1
if any(len(v)>1 for v in values.values()) or (repo_env_mode=="ambiguous" and not values["repo"] and not values["base"]): print("ambiguous"); raise SystemExit
if values["base"] and not re.fullmatch(r"[A-Za-z0-9_./-]+",values["base"][0]): print("invalid"); raise SystemExit
if values["repo"] and not re.fullmatch(r"[A-Za-z0-9_.:-]+(?:/[A-Za-z0-9_.-]+)+",values["repo"][0]): print("invalid"); raise SystemExit
if repo_env_mode=="set" and not re.fullmatch(r"[A-Za-z0-9_.:-]+(?:/[A-Za-z0-9_.-]+)+",repo_env_value): print("invalid"); raise SystemExit
if values["head"]:
 h=values["head"][0]
 if cli=="gh" and h.count(":")==1:
  owner,branch=h.split(":",1)
  if not re.fullmatch(r"[A-Za-z0-9-]+",owner) or not re.fullmatch(r"[A-Za-z0-9_./-]+",branch): print("invalid"); raise SystemExit
 elif not re.fullmatch(r"[A-Za-z0-9_./-]+",h): print("invalid"); raise SystemExit
print("ok\t%s\t%s\t%s\t%s\t%s\t%s\t%s"%(cli,values["base"][0] if values["base"] else "~",values["head"][0] if values["head"] else "~",values["repo"][0] if values["repo"] else "~",",".join(labels) if labels else "~",repo_env_mode,repo_env_value if repo_env_value else "~"))' "$COMMAND" "$HOOK_DIR/../lib" 2>/dev/null || echo invalid)
IFS=$'\t' read -r ROUTE_STATUS ROUTE_CLI ROUTE_BASE ROUTE_HEAD ROUTE_REPO ROUTE_LABELS ROUTE_REPO_ENV_MODE ROUTE_REPO_ENV <<< "$ROUTE_PARSE"
if [[ "$ROUTE_STATUS" == "help" ]]; then
    exit 0
fi
if [[ "$ROUTE_STATUS" == "ambiguous" || "$ROUTE_STATUS" == "invalid" ]]; then
    # Task-specific guards (#1913): with no selected Task, a route this parser
    # cannot bind is not a proven main-role violation. A literal main-role
    # base selector still blocks, and a server-side pr-base-guard workflow
    # (where installed) enforces the effective base. A selected Task stays strict.
    # Quotes and backslashes are removed first so spliced spellings such as
    # "ma""in" still read as main. Relaxing requires one explicit literal
    # non-main base: an omitted or expanded base may resolve to main.
    ROUTE_TEXT="${COMMAND//[\"\'\\]/}"
    BASE_SELECTOR_RE='(^|[[:space:]])(--base|-B|--target-branch)(=|[[:space:]]+)([^[:space:];&|]+)'
    MAIN_SELECTOR_RE='(^|[[:space:]])(--base|-B|--target-branch|-b)(=|[[:space:]]*)(refs/heads/)?(main|master|prod|production|trunk|stable|release)([[:space:];&|]|$)'
    LITERAL_BASE=""
    [[ "$ROUTE_TEXT" =~ $BASE_SELECTOR_RE ]] && LITERAL_BASE="${BASH_REMATCH[4]}"
    # gh takes the last selector, so any second spelling (including one glued
    # behind a mid-word #) leaves the effective base unknown.
    BASE_COUNT=$(printf '%s' "$ROUTE_TEXT" | grep -oE '(^|[^A-Za-z0-9-])(--base|-B|--target-branch)(=|[[:space:]]|$)' | wc -l | tr -d ' ')
    [[ "$BASE_COUNT" == "1" ]] || LITERAL_BASE=""
    # Any GH_REPO manipulation keeps the block: the target repository and its
    # default base are exactly what the parser could not bind.
    if [[ -n "$LITERAL_BASE" && "$LITERAL_BASE" != *'$'* && "$LITERAL_BASE" != *'`'* \
          && ! "$ROUTE_TEXT" =~ $MAIN_SELECTOR_RE && "$COMMAND" != *GH_REPO* ]]; then
        CCP_HOOK_INPUT_JSON=$(printf '%s' "$INPUT" | python3 "$HOOK_DIR/../lib/hook_payload.py" 2>/dev/null || true)
        export CCP_HOOK_INPUT_JSON
        UNBOUND=$(printf '%s' "$COMMAND" | python3 "$HOOK_DIR/../lib/resolve-think-gate.py" \
            --workspace "${CRAFT_AGENT_WORKSPACE:-$(dirname "$(dirname "$HOOK_DIR")")}" --task-unbound 2>/dev/null || echo 0)
        if [[ "$UNBOUND" == "1" ]]; then
            # Classification grants the review-venue exception only for a
            # proven main route, so an unbound unresolved route is not one.
            [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "not-main-role"
            echo "pr-base-guard: PR route not parsed and no Task is selected; continuing (a server-side base guard, where installed, still applies)." >&2
            exit 0
        fi
    fi
    echo "BLOCKED: PR base/head selectors must each appear once with an unambiguous value; route parsing could not bind the effective CLI arguments." >&2
    exit 2
fi
if [[ "$ROUTE_STATUS" == "none" || -z "$ROUTE_STATUS" ]]; then
    exit 0
fi
[[ "$ROUTE_BASE" == "~" ]] && ROUTE_BASE=""
[[ "$ROUTE_HEAD" == "~" ]] && ROUTE_HEAD=""
[[ "$ROUTE_REPO" == "~" ]] && ROUTE_REPO=""
[[ "$ROUTE_LABELS" == "~" ]] && ROUTE_LABELS=""
[[ "$ROUTE_REPO_ENV" == "~" ]] && ROUTE_REPO_ENV=""
if [[ -z "$ROUTE_REPO" && "$ROUTE_REPO_ENV_MODE" == "set" ]]; then ROUTE_REPO="$ROUTE_REPO_ENV"; fi

# Yield on multi-statement-with-cd shapes (mirrors branch-guard.sh / self-review.sh).
CD_COUNT=$(echo "$COMMAND" | { grep -oE '(^|[^[:alnum:]])cd[[:space:]]' 2>/dev/null || true; } | wc -l | tr -d ' ')
if [[ "$CD_COUNT" -gt 0 ]]; then
    if [[ "$CD_COUNT" -gt 1 ]] || [[ "$COMMAND" == *$'\n'* || "$COMMAND" == *';'* || "$COMMAND" == *'||'* ]]; then
        exit 0
    fi
fi

# Resolve effective repo dir (follow leading-cd pattern from branch-guard).
EFFECTIVE_CWD="$CWD"
if [[ "$COMMAND" =~ ^[[:space:]]*cd[[:space:]]+([^[:space:];&]+) ]]; then
    CD_TARGET="${BASH_REMATCH[1]}"
    CD_TARGET="${CD_TARGET%\"}"; CD_TARGET="${CD_TARGET#\"}"
    CD_TARGET="${CD_TARGET%\'}"; CD_TARGET="${CD_TARGET#\'}"
    case "$CD_TARGET" in
        /*) ;;
        *) CD_TARGET="$CWD/$CD_TARGET" ;;
    esac
    if [[ -d "$CD_TARGET" ]]; then
        # A registered linked worktree has a different top-level path but
        # shares the same git-common-dir. Accept that one-repository case so
        # a literal leading `cd /path/to/worktree && gh pr create ...` can be
        # classified against its actual head. Separate clones/repositories
        # and unresolved paths keep the existing yield posture.
        git_common_dir() {
            local dir="$1" top common
            top=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null || echo "")
            common=$(git -C "$dir" rev-parse --git-common-dir 2>/dev/null || echo "")
            [[ -n "$top" && -n "$common" ]] || return 1
            [[ "$common" == /* ]] || common="$top/$common"
            (cd "$common" 2>/dev/null && pwd -P)
        }
        OUTER_COMMON=$(git_common_dir "$CWD" 2>/dev/null || echo "")
        TARGET_COMMON=$(git_common_dir "$CD_TARGET" 2>/dev/null || echo "")
        if [[ -z "$TARGET_COMMON" || "$OUTER_COMMON" != "$TARGET_COMMON" ]]; then
            exit 0
        fi
        EFFECTIVE_CWD="$CD_TARGET"
    else
        exit 0
    fi
fi

if [[ -z "$EFFECTIVE_CWD" ]]; then
    exit 0
fi

# Extract the PR/MR target branch from the command. Both CLIs have
# their own flag shape:
#   gh pr create:   --base / --base= / -B  (GitHub)
#   glab mr create: --target-branch / --target-branch= / -b  (GitLab)
# We only need the next bare word; both CLIs accept branch names with
# no special characters in the role synonyms we care about.
PR_BASE="$ROUTE_BASE"
if [[ -z "$PR_BASE" ]]; then
    # self-review uses this mode only to decide whether a *named* production
    # route may use the review-venue exception. Keep that classification
    # local-only: an implicit remote default cannot grant the exception.
    if [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]]; then
        echo "not-main-role"
        exit 0
    fi
    if [[ "$ROUTE_CLI" == "glab" ]]; then
        GLAB_REPO_OPTION=""
        [[ -n "$ROUTE_REPO" ]] && GLAB_REPO_OPTION="-R $ROUTE_REPO"
        PR_BASE=$(cd "$EFFECTIVE_CWD" && glab $GLAB_REPO_OPTION repo view --output json 2>/dev/null | python3 "$EXTRACT" default_branch 2>/dev/null || echo "")
    else
        # gh pr create resolves an omitted base in this order:
        # explicit --base, branch.<head>.gh-merge-base, repository default.
        # The head selector can be supplied as --head owner:branch; GitHub CLI
        # reads that branch's config, so use the same effective branch here.
        CONFIG_BRANCH="$ROUTE_HEAD"
        if [[ "$CONFIG_BRANCH" == *:* ]]; then
            CONFIG_BRANCH="${CONFIG_BRANCH#*:}"
        fi
        if [[ -z "$CONFIG_BRANCH" ]]; then
            CONFIG_BRANCH=$(git -C "$EFFECTIVE_CWD" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "")
        fi
        if [[ -n "$CONFIG_BRANCH" ]]; then
            PR_BASE=$(git -C "$EFFECTIVE_CWD" config --get "branch.${CONFIG_BRANCH}.gh-merge-base" 2>/dev/null || echo "")
        fi
        if [[ -z "$PR_BASE" ]]; then
            if [[ -n "$ROUTE_REPO" ]]; then
                PR_BASE=$(cd "$EFFECTIVE_CWD" && gh repo view "$ROUTE_REPO" --json defaultBranchRef --jq '.defaultBranchRef.name' 2>/dev/null || echo "")
            elif [[ "$ROUTE_REPO_ENV_MODE" == "clear" ]]; then
                PR_BASE=$(cd "$EFFECTIVE_CWD" && env -u GH_REPO gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name' 2>/dev/null || echo "")
            else
                PR_BASE=$(cd "$EFFECTIVE_CWD" && gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name' 2>/dev/null || echo "")
            fi
        fi
    fi
    if [[ -z "$PR_BASE" ]]; then
        exit 0
    fi
fi

# Main-role synonyms (mirror skills/git-workflow/develop-guard/SKILL.md).
case "$PR_BASE" in
    main|master|prod|production|trunk|stable|release)
        ;;
    *)
        # Base is not main-role; no enforcement applies.
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "not-main-role"
        exit 0
        ;;
esac

# At this point: base is a main-role branch. Allow if head is
# develop-role, release/*, promote/*, hotfix/*, or the command carries
# the hotfix-direct-to-main bypass label.

# Bypass label check first (cheap; doesn't need git).
if [[ ",$ROUTE_LABELS," == *,hotfix-direct-to-main,* ]]; then
    [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
    exit 0
fi

# Resolve the head branch. Per #648: prefer the explicit --head arg (or
# glab's -s / --source-branch) if present. Only fall back to the cwd branch
# when no head arg is passed. Reading git-rev-parse unconditionally caused
# a false-block when the operator invoked `gh pr create --head promote/foo`
# from a feature branch: the cwd branch was reported (feature/*) but the
# operator's intent was promote/foo, which is an allowed shape.
HEAD_BRANCH="$ROUTE_HEAD"
if [[ "$ROUTE_CLI" == "gh" && "$HEAD_BRANCH" == *:* ]]; then
    HEAD_BRANCH="${HEAD_BRANCH#*:}"
fi
if [[ -z "$HEAD_BRANCH" ]]; then
    HEAD_BRANCH=$(git -C "$EFFECTIVE_CWD" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "")
fi
if [[ -z "$HEAD_BRANCH" ]]; then
    exit 0
fi

# Allow develop-role heads (canonical promote) and release/promote/hotfix shapes.
# `release-backport/*` is also a valid main PR proposal shape. The universal
# task mutation guard still requires the exact current-Task source authorization;
# this branch-name check grants no publication, review or merge authority.
case "$HEAD_BRANCH" in
    develop|dev|development|next|integration|staging|develop-next)
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
        exit 0
        ;;
    release/*|release-backport/*|promote/*|hotfix/*)
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
        exit 0
        ;;
esac

# Block. Print the develop-guard skill's remediation; the message is
# the operator-facing surface for this hook and must point at the
# canonical skill, not just complain.
# Detect which CLI matched to surface the right remediation flag name.
if [[ "$ROUTE_CLI" == "glab" ]]; then
    REMEDIATION_FLAG="--target-branch develop"
    CLI_LABEL="glab mr create"
else
    REMEDIATION_FLAG="--base develop"
    CLI_LABEL="gh pr create"
fi

cat >&2 <<EOF
BLOCKED: $CLI_LABEL targets main-role branch '$PR_BASE' but head '$HEAD_BRANCH'
is not develop-role / promote / release / hotfix, and the command does
not carry the 'hotfix-direct-to-main' label.

Per skills/git-workflow/develop-guard/SKILL.md (the curation invariant):
main-role is the curated best of all work; develop-role is the origin
where experiments compete for promotion. Feature/task/bugfix PRs/MRs
target the develop-role branch, not main.

Remediation:
  - Re-target the PR/MR: \`$REMEDIATION_FLAG\` (or your repo's develop-role synonym).
  - If this is a deliberate release/promote/hotfix shape, rename the head
    branch to match \`release/*\` / \`promote/*\` / \`hotfix/*\`.
  - If this is a deliberate hotfix that must bypass develop, add
    \`--label hotfix-direct-to-main\` (audit trail in the PR/MR's label
    history; matches the server-side guard in pr-base-guard.yml and
    templates/gitlab-pr-base-guard.yml).

See develop-guard/SKILL.md for the full decision tree.
EOF
exit 2
