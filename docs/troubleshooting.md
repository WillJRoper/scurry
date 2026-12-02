# Troubleshooting

**Every item is `UNDECIDED` with `Operation not permitted` (macOS).**
macOS revoked access to the scratch folder, usually after Python or Claude
Code updated. Grant Full Disk Access again to the binaries listed in
[installation](installation.md#macos) and restart the terminal.

**The first scheduled run did nothing for hours (macOS).**
It was waiting at a macOS permission prompt. Run scurry once by hand from the
same Python, accept the prompts, and later runs go through unattended.

**A file can't be read even with Full Disk Access (macOS).**
Some files carry a `com.apple.macl` attribute that ties them to the app that
created them. scurry logs them as `UNDECIDED ... unreadable`; move them by
hand.

**`AGENT FAILED` with an authentication error.**
The interactive login expired. Set up a long-lived token as described in
[scheduling](scheduling.md#tokens).

**`Exec format error` or `claude: not found` mid-run.**
Claude Code updated itself while scurry was running. scurry retries each
agent three times, a minute apart, which covers the update. If it persists,
check that `claude` runs in a fresh shell.

**`claude: not found` under launchd, systemd or cron.**
Schedulers start with a minimal PATH. scurry adds `~/.local/bin`,
`/opt/homebrew/bin` and `/usr/local/bin`; if `claude` lives elsewhere, set
`PATH` in the scheduler (`EnvironmentVariables` in launchd, `Environment=`
in systemd).

**Many `DENIED` lines.**
Agents tried commands outside their allowlist, e.g. pipes or `for` loops.
They retry with simpler commands, so this is normally harmless. Lots of
denials of one command in one run suggest a prompt worth tightening in
`rules.md` (see [configuration](configuration.md#rulesmd-and-rolesmd)).

**Lots of low-confidence decisions or odd destinations.**
Make `~/.config/scurry/profile.md` more specific, and create the folder structure you want
(even empty folders guide the agents). Read the debate in the report to see
what the agents argued about.

**Items keep landing in a new folder next to an existing one.**
Critics should propose merging them. If it keeps happening, name the right
folder and the wrong spelling in `profile.md`.

**`tomllib` not found.**
Python is older than 3.11. Reinstall with a newer one, e.g.
`pipx install --python python3.12 git+https://github.com/WillJRoper/scurry.git`.

**`scurry: missing .../config.toml`.**
Run `scurry --init`, then edit the files it creates.

**A browser tab opens at midnight.**
Add `--no-gui` to the scheduled command.
