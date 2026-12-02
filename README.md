# scurry

A scurry (team) of Squirrels (Claude agents) that file away acrons (files) in a scratch folder: your Downloads,
a desktop dump, wherever things pile up. Every item gets a home or is flagged
for deletion; nothing is left unsorted, and nothing is deleted.

Specialist agents open every file and propose where it goes. Adversarial
critics challenge the plan, the specialists defend it, and a judge rules.
Only then does scurry move anything, and only into folders you allow.
A live dashboard shows the debate as it happens.

Runs on **macOS** and **Linux**; on Windows, use WSL2.

## Quick start

You need Python 3.11+ and [Claude Code](https://docs.claude.com/en/docs/claude-code/setup),
signed in.

```sh
pipx install git+https://github.com/WillJRoper/scurry.git
scurry --init        # creates ~/.config/scurry/config.toml and profile.md
                     # edit both: what to sort, where things may go, who you are
scurry --dry-run     # plan and debate, move nothing
scurry               # file everything
```

On macOS, give your terminal, Python and `claude` Full Disk Access first
([details](docs/installation.md#macos)).

## Documentation

- [Installation](docs/installation.md): requirements and permissions per
  platform, including WSL
- [Configuration](docs/configuration.md): `config.toml`, writing a good
  `profile.md`, overriding prompts, tunables
- [Nightly runs](docs/scheduling.md): tokens, launchd, systemd, cron and
  Task Scheduler
- [How it works](docs/how-it-works.md): the pipeline, safety model, logs,
  undo and cost
- [Troubleshooting](docs/troubleshooting.md)

## Repository layout

```
src/scurry/
  cli.py          the pipeline, dashboard server and CLI
  dashboard.html  live dashboard and saved report
  prompts/        rules.md (shared rules) and roles.md (one section per agent)
  examples/       starting config.toml and profile.md for `scurry --init`
docs/             user documentation
```

## Licence

MIT
