# scurry

A scurry (team) of Squirrels (Claude agents) that file away acrons (files) in a scratch folder: your Downloads,
a desktop dump, wherever things pile up. Every item gets a home or is flagged
for deletion; nothing is left unsorted, and nothing is deleted.

## How it works

1. **Pre-pass** (script): exact duplicates by SHA-256 and OS junk are flagged.
2. **Plan**: specialist agents for text, documents, images, media and
   bundles (folders, archives, installers) open every item and propose a
   destination, citing evidence.
3. **Critique**: adversarial critics challenge the plan and propose folder
   merges where agents invented inconsistent names.
4. **Defence**: the original specialists concede or rebut each objection.
5. **Judgement**: a judge rules on disputes.
6. **Execute** (script): moves files into the allowed roots only, never
   overwriting. Redundant items go to `<scratch>/RemovalCandidates` for you to
   delete by hand.

Agents run headless (`claude -p`) with a read-only allowlist of commands
(no `rm`, `mv`, `find`, writes or edits). Only the script moves files, and
every move is logged for undo.

A live dashboard opens in your browser during a run, showing agents, the
debate and every decision. A static copy is saved as a report when it ends.

## Requirements

- macOS (uses `mdls`, `textutil`, `open` and the Keychain)
- Python 3.11+ (standard library only)
- [Claude Code](https://claude.com/claude-code), signed in
- Optional: `ffprobe` (from ffmpeg) for audio and video metadata

## Setup

```sh
git clone https://github.com/WillJRoper/scurry.git
cd scurry
cp config.example.toml config.toml    # scratch folder and allowed roots
cp profile.example.md profile.md      # who you are and where things go
```

`profile.md` is the important part. Agents read it before every decision, so
describe your work and projects and say what belongs in each root. Both files
are gitignored.

Grant Full Disk Access (System Settings > Privacy & Security) to your
terminal, to the Python you run scurry with and to the `claude` binary, or
macOS will block access to Downloads. You may need to grant it again after
those binaries update.

## Usage

```sh
./scurry.py --dry-run   # plan and debate, move nothing
./scurry.py             # file everything
./scurry.py --no-gui    # no dashboard
```

Items modified in the last 24 hours and partial downloads are skipped.
Logs live in `~/Library/Logs/scurry/`:

| File | Contents |
|---|---|
| `DATE.log` | every decision, objection and move |
| `DATE-debate.json` | the plan, objections, defences and verdict |
| `DATE-moves.tsv` | `source<TAB>target` for each move (undo with `mv`) |
| `DATE-report.html` | static dashboard |
| `costs.tsv` | estimated usage per run |

Expect roughly $0.03 of usage per item. Batch sizes and parallelism are
set at the top of `scurry.py`.

### Nightly runs

Store a long-lived token so unattended runs survive login expiry:

```sh
claude setup-token
security add-generic-password -a "$USER" -s scurry -w <token>
```

Then add a LaunchAgent at `~/Library/LaunchAgents/com.example.scurry.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.example.scurry</string>
  <key>ProgramArguments</key>
  <array>
    <string>/opt/homebrew/bin/python3</string>
    <string>/path/to/scurry/scurry.py</string>
    <string>--no-gui</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>0</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardErrorPath</key><string>/tmp/scurry.err</string>
</dict>
</plist>
```

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.scurry.plist
```

launchd runs a missed job when the Mac wakes.

## Customising

- `rules.md`: rules every agent follows (shell use, folder creation,
  what counts as a removal candidate).
- `roles.md`: one `## name` section per agent role.
- `profile.md`: you and your folders.
- `config.toml`: scratch folder, allowed roots, Keychain service.

## Licence

MIT
