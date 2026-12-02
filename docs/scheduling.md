# Nightly runs

scurry is built to run unattended. Schedule it with `--no-gui` so it doesn't
open a browser tab in the middle of the night; the report is saved either
way.

## Tokens

The interactive `claude` login expires after a while, which breaks
unattended runs. Create a long-lived token once:

```sh
claude setup-token
```

Then store it where scurry can find it, using the service name you set as
`keychain_service` in `config.toml` (`scurry` below).

**macOS Keychain**

```sh
security add-generic-password -a "$USER" -s scurry -w '<token>'
```

**Linux Secret Service** (GNOME Keyring, KWallet), for desktops:

```sh
secret-tool store --label="scurry" service scurry
# paste the token at the prompt
```

The keyring must be unlocked when the job runs, which it usually is while
you are logged in.

**Environment file**, for headless Linux or WSL: put the token in a file
only you can read and load it in the scheduler (shown below):

```sh
mkdir -p ~/.config/scurry
printf 'CLAUDE_CODE_OAUTH_TOKEN=%s\n' '<token>' > ~/.config/scurry/env
chmod 600 ~/.config/scurry/env
```

## macOS: launchd

Save as `~/Library/LaunchAgents/com.example.scurry.plist`, with the path
from `command -v scurry`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.example.scurry</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/you/.local/bin/scurry</string>
    <string>--no-gui</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>0</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardErrorPath</key><string>/Users/you/Library/Logs/scurry/launchd.err</string>
</dict>
</plist>
```

Load it, and optionally trigger it once to test:

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.scurry.plist
launchctl kickstart gui/$(id -u)/com.example.scurry
```

If the Mac is asleep at midnight, launchd runs the job when it wakes. The
Python behind `scurry` needs Full Disk Access; see
[installation](installation.md#macos).

To remove it:

```sh
launchctl bootout gui/$(id -u)/com.example.scurry
```

## Linux: systemd user timer

`~/.config/systemd/user/scurry.service`:

```ini
[Unit]
Description=File away the scratch folder with scurry

[Service]
Type=oneshot
ExecStart=%h/.local/bin/scurry --no-gui
# Headless machines: load the token from a file (see Tokens)
EnvironmentFile=-%h/.config/scurry/env
```

`~/.config/systemd/user/scurry.timer`:

```ini
[Unit]
Description=Run scurry nightly

[Timer]
OnCalendar=*-*-* 00:00
Persistent=true

[Install]
WantedBy=timers.target
```

```sh
systemctl --user daemon-reload
systemctl --user enable --now scurry.timer
systemctl --user start scurry.service    # run once now to test
journalctl --user -u scurry.service      # its output
```

`Persistent=true` runs a missed job after the machine boots. User timers
only run while you are logged in; to run them regardless, enable lingering
once with `loginctl enable-linger "$USER"`.

## Linux: cron

If you prefer cron (missed runs are skipped, not caught up):

```cron
0 0 * * * . "$HOME/.config/scurry/env"; export CLAUDE_CODE_OAUTH_TOKEN; "$HOME/.local/bin/scurry" --no-gui >> "$HOME/.local/state/scurry/cron.log" 2>&1
```

## Windows: Task Scheduler + WSL

Create a basic task that runs daily at midnight with:

- Program: `wsl.exe`
- Arguments: `-d Ubuntu -- bash -lc "set -a; . ~/.config/scurry/env; ~/.local/bin/scurry --no-gui"`

Untested; see [installation](installation.md#windows-wsl2).

## Checking on runs

Follow a run live with:

```sh
tail -f ~/Library/Logs/scurry/$(date +%F).log     # macOS
tail -f ~/.local/state/scurry/$(date +%F).log     # Linux
```

The last line of a finished run is `report: <path>`; open it in a browser.
`costs.tsv` in the same folder has one line per run.
