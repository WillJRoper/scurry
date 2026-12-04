# How it works

## Pipeline

1. **Collect** (script). Every top-level item in the scratch folder, except
   `RemovalCandidates`, partial downloads, Office lock files and anything
   modified in the last 24 hours. Folders are treated as single items.
2. **Pre-pass** (script). OS junk (`.DS_Store`, `Thumbs.db`, empty files,
   caches) and exact duplicates by SHA-256 become removal candidates. Of a
   set of duplicates, the copy without ` (1)` / ` copy` and with the shortest
   name is kept.
3. **Plan.** Items are grouped by kind (text, documents, images, media,
   bundles) and handed in batches to specialist agents. Each opens every item,
   reads metadata such as the download URL, searches existing folders, and
   returns a destination, a confidence and the evidence for it. Items an agent
   skips are retried once.
4. **Critique.** Adversarial critics (three over 100 items, otherwise one)
   review the whole plan, object where they have a better answer backed by
   evidence, and propose folder merges where agents invented different names
   for the same thing.
5. **Defence.** The original specialists answer each objection with
   *concede* or *rebut*.
6. **Judgement.** A judge rules on every dispute and settles the folder
   merges.
7. **Execute** (script). Each decision is checked and carried out.

Agents use Claude Sonnet through `claude -p`, with structured JSON output and
a spend cap per agent.

## Safety model

- **Agents are read-only.** They may use Read, Glob, Grep and a fixed list of
  read-only shell commands (`READ_CMDS` in `src/scurry/cli.py`). Write, Edit, `rm`
  and `mv` are explicitly denied, and commands that can run other programs
  (`find -exec`, `xargs`, `awk`) are left out. Anything else is refused, not
  prompted for (`--permission-mode dontAsk`), and logged as `DENIED`.
- **Only the script moves files**, and only into the configured roots. A
  destination outside them is refused.
- **Nothing is overwritten.** If the target name exists and the contents are
  identical, the item becomes a removal candidate. If they differ, it is
  renamed `name (from Downloads YYYY-MM-DD).ext`. If that exists too, the item
  stays put.
- **Nothing is deleted.** Removal candidates are moved to
  `<scratch>/RemovalCandidates` for you to review and delete.
- **Every move is logged** for undo.

## Logs and reports

In `~/Library/Logs/scurry/` (macOS) or `$XDG_STATE_HOME/scurry/`, default
`~/.local/state/scurry/` (Linux):

| File | Contents |
|---|---|
| `DATE.log` | every decision, objection, move and failure |
| `DATE-HHMM-debate.json` | the plan, objections, defences, proposed merges, verdict and final decisions |
| `DATE-moves.tsv` | `source<TAB>target` for every move |
| `DATE-HHMM-report.html` | self-contained copy of the dashboard at the end of the run |
| `costs.tsv` | date, dry or real, item count and estimated USD for every run |

Log lines to look for:

- `MOVED` / `CANDIDATE`: what happened (in a dry run, what would happen).
- `UNDECIDED`: the item stayed put (unreadable, name clash, destination
  outside the roots, or no agent decided). It is retried next run.
- `DENIED`: an agent tried a command outside its allowlist. Usually harmless;
  it retries with a simpler command.
- `AGENT FAILED`: an agent errored or hit its spend cap; its items are
  retried.

## Dashboard

Unless `--no-gui` is given, the script serves a live dashboard on a random
`127.0.0.1` port and opens it in your browser. It shows the phase, the agents
running, where items are heading, the debate (each disputed item with the
critics' arguments, the defence and the ruling), the activity log and a
filterable table of decisions. The page is only reachable from your machine
and stops with the run; the saved report is a static copy of it.

## Undo

To undo a run, move every file back:

```sh
while IFS=$'\t' read -r src tgt; do mv -n "$tgt" "$src"; done < ~/Library/Logs/scurry/2026-01-31-moves.tsv
```

Folders the run created are left in place, empty.

## Cost

A run costs roughly $0.03 per item, more for large PDFs and images and less
for tiny text files. A first run on a cluttered Downloads folder of 750 items
cost about $25. Nightly runs on a day's downloads cost cents. Runs use your
Claude subscription or API key, whichever Claude Code is signed in with;
`costs.tsv` shows the estimated USD equivalent.
