# Configuration

Your files live in `~/.config/scurry/` (or `$XDG_CONFIG_HOME/scurry/`).
`scurry --init` creates the first two from the examples in
`src/scurry/examples/`.

| File | Required | What it controls |
|---|---|---|
| `config.toml` | yes | scratch folder, allowed roots, token lookup |
| `profile.md` | yes | who you are and where things go |
| `rules.md` | no | overrides the built-in rules every agent follows |
| `roles.md` | no | overrides the built-in task for each agent |

scurry refuses to run without `config.toml` and `profile.md`.

## config.toml

```toml
scratch = "~/Downloads"
roots = ["Documents", "Projects", "Work", "Pictures", "Movies", "Music"]
keychain_service = "scurry"
```

- **`scratch`**: the folder to empty. Items modified in the last 24 hours,
  partial downloads (`.crdownload`, `.part`, ...) and Office lock files
  (`~$*`) are skipped and picked up by a later run. `RemovalCandidates` is
  created inside it.
- **`roots`**: top-level folders under your home folder that files may be
  moved into. This is a hard limit enforced by the script, not a suggestion
  to the agents: a decision pointing anywhere else is logged as `UNDECIDED`
  and the item stays put. Agents see the first two levels of every root, so
  list them in a meaningful order. When there are more than 100 items, the
  roots are split, in this order, into three groups with one critic each.
- **`keychain_service`**: where to find a long-lived token for unattended
  runs: the macOS Keychain service name, or the `service` attribute for
  Linux `secret-tool`. Leave it empty to skip the lookup. A
  `CLAUDE_CODE_OAUTH_TOKEN` already set in the environment always wins. See
  [scheduling](scheduling.md#tokens).

## profile.md

This is the most important file. It is pasted into every agent's prompt
after `rules.md`, so it decides how well your files are filed. Two sections
work well:

**About the owner.** Your job, projects, collaborators, events, clients and
side projects, with the names that appear inside files (code names, journal
names, client names). Agents match evidence such as a PDF's author list, a
log's run directory or a plot's axis labels against these names.

**Where things go.** One bullet per root, saying what belongs there and how
it is organised inside: one folder per project, year subfolders, and so on.
Add hard rules the agents should never break, e.g. "job applications go to
~/Jobs, never ~/Documents/Jobs", and say where secrets and identity
documents go.

Tips:

- Be specific. "Anything tied to a research project, including logs, job
  output, plots and data" beats "research stuff".
- Name things the agents keep getting wrong. After a run, read the debate in
  the report: repeated objections show where the profile is vague.
- Folders that exist already guide the agents more than any prose. Create
  the structure you want, even empty, and agents will reuse it.

## rules.md and roles.md

The built-in prompts are in `src/scurry/prompts/`. To change them for
yourself, e.g. the removal-candidate criteria or how hard critics push, copy
one into `~/.config/scurry/` and edit the copy; it replaces the built-in file
completely. To change them for everyone, edit the originals and send a pull
request.

`rules.md` may use two placeholders: `{scratch}` (the scratch folder) and
`{os}` (macOS or Linux).

`roles.md` holds one `## name` section per role: `planner`, one
`specialist-<kind>` per file kind (`text`, `documents`, `images`, `media`,
`bundles`), `critic`, `defender` and `judge`. File kinds come from extensions
in `KINDS` in `cli.py`; anything unlisted, and every folder,
goes to `bundles`.

## Tunables in cli.py

At the top of `src/scurry/cli.py`:

- `WORKERS`: agents running at once (default 4).
- `BATCH`: items per specialist agent (images 12, media 15, others 20).
- `READ_CMDS`: the read-only shell commands agents may run. Do not add
  commands that can write, delete or run other programs (`find`, `xargs`,
  `awk`, `sed -i`, ...).
- Per-agent spend caps (`budget`) are passed where each role is called.
