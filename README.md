# Claude Code Configurations (Public)

Skills, short rules and one guard that help AI agents deliver good work quickly.

An ordinary change is: tests green, merge, deploy, look at it. Extra steps exist only for what cannot be undone. The [kernel](skills/KERNEL.md) lists the few things that are refused. Everything else in this repository is advice.

[![Latest release](https://img.shields.io/github/v/release/siege-analytics/claude-configs-public?label=latest)](https://github.com/siege-analytics/claude-configs-public/releases) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Contents

| Path | What it is |
|---|---|
| `skills/KERNEL.md` | The only text that is always loaded |
| `skills/_*-rules.md` | Rules for code, tests, evidence, writing and working together |
| `skills/<name>/` | Skills, loaded when a task needs them |
| `skills/shelves/` | Skills drawn from books, for reading on demand |
| `projects/` | Rules and skills for one repository only. See [how to add one](projects/CONTRIBUTING.md) |
| `hooks/` | The guard |
| `catalog/resolver-manifest.json` | Which skills load for which prompt |
| `bin/` | Build, install and the coherence test |

## Install

```bash
git clone https://github.com/siege-analytics/claude-configs-public.git
cd claude-configs-public
bash bin/install.sh
```

It finds Craft Agent workspaces, or sets up Claude Code in the project if there are none. Your own settings and files are kept; where they conflict it says so.

| Option | Use |
|---|---|
| `--claude-home "$HOME/.claude"` | Claude Code, for the whole user account |
| `--codex-home "$HOME/.codex"` | Codex |
| `--workspace NAME` | One Craft workspace |
| `--include-global-preferences` | Also update Craft preferences shared by all workspaces |

Install from a clean checkout of the current remote `main`. Running it again updates the installation. A new session picks up the change.

## Ready-made packages

Each release on `main` publishes four branches, each with matching tags such as `v1.0.0-flat`:

| Branch | For |
|---|---|
| `release/nested` | Claude Code |
| `release/flat` | Craft Agent |
| `release/claude-code` | Claude Code, complete package |
| `release/craft-agent` | Craft Agent, complete package |

```bash
git subtree add --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git release/nested --squash
```

Pin to one of those tags, not to the source tag: the source still has unresolved references. Every release carries a manifest with the exact commits and checksums. Versions follow [SemVer](https://semver.org/); see the [changelog](CHANGELOG.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

The shelves adapt two MIT-licensed libraries: [ZLStas/skills](https://github.com/ZLStas/skills) and [wondelai/skills](https://github.com/wondelai/skills). The idea of shelves comes from [GBrain](https://github.com/garrytan/gbrain). The PostGIS skill draws on *Mastering PostGIS* (Witkowski, Chojnacki, Mackiewicz, 2017), *PostGIS in Action* (Obe and Hsu, 2021), Paul Ramsey's blog and Crunchy Data's material. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

MIT licensed: see [LICENSE](LICENSE).
