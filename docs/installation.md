# Installation

scurry runs on **macOS** and **Linux**. On **Windows**, run it inside WSL2
(see below). It needs only the Python standard library and the Claude Code
CLI.

## Requirements

| | macOS | Linux | Windows (WSL2) |
|---|---|---|---|
| Python 3.11+ | Homebrew `python3`, or the python.org installer | distro package (Ubuntu 24.04+, Fedora 38+, Debian 13+ ship 3.11+) | as Linux |
| Claude Code CLI | required | required | required, inside WSL |
| `ffprobe` (optional, for audio/video metadata) | `brew install ffmpeg` | `apt install ffmpeg` / `dnf install ffmpeg` | as Linux |
| Download-URL metadata | built in (`mdls`) | `getfattr`: `apt install attr` / `dnf install attr` | as Linux |
| Token storage (optional, for unattended runs) | Keychain, built in | `secret-tool`: `apt install libsecret-tools` / `dnf install libsecret`, or an env file | env file |

Install Claude Code by following the
[official setup guide](https://docs.claude.com/en/docs/claude-code/setup),
then run `claude` once and sign in.

## Install scurry

With [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/):

```sh
pipx install git+https://github.com/WillJRoper/scurry.git
# or
uv tool install git+https://github.com/WillJRoper/scurry.git
```

Either puts a `scurry` command in `~/.local/bin`. To hack on it instead,
clone the repository and install it in editable mode:

```sh
git clone https://github.com/WillJRoper/scurry.git
cd scurry
pipx install -e .
```

`src/scurry/cli.py` has no dependencies, so `python3 src/scurry/cli.py` also
runs straight from a clone without installing anything.

## Configure

```sh
scurry --init
```

This creates `config.toml` and `profile.md` in `~/.config/scurry/` (or
`$XDG_CONFIG_HOME/scurry/`). Edit both before the first run; see
[configuration](configuration.md). They live outside the package, so
upgrading never touches them.

## Permissions

### macOS

macOS protects Downloads, Desktop and Documents. Give **Full Disk Access**
(System Settings > Privacy & Security > Full Disk Access) to:

- your terminal app, for manual runs
- the Python binary that runs scurry. pipx and uv run it from a virtual
  environment whose `python` is a symlink; grant access to the real binary
  it points to:
  `readlink -f "$(head -1 "$(command -v scurry)" | cut -c3-)"`
- the `claude` binary (resolve it with `readlink -f "$(command -v claude)"`)

macOS ties these grants to the binary, so updating Python or Claude Code can
silently revoke them. If a run logs `Operation not permitted`, grant access
again.

### Linux

No extra permissions are needed: scurry runs as you and can only reach what
you can.

## Windows (WSL2)

Windows is not supported natively, because the agents use POSIX shell
tools. Inside WSL2 (Ubuntu or similar):

1. Install Python 3.11+, Claude Code and the optional tools as for Linux.
2. Install scurry inside WSL as above.
3. Point `scratch` at your Windows Downloads folder:
   `scratch = "/mnt/c/Users/<you>/Downloads"`.
4. Only roots under your WSL home are allowed. To file into Windows
   folders, symlink them into your WSL home first, e.g.
   `ln -s /mnt/c/Users/<you>/Documents ~/Documents`.
5. Run with `--no-gui` and open the printed dashboard URL in a Windows
   browser (WSL forwards localhost).

The WSL setup has not been tested; reports are welcome.

## Check it works

```sh
scurry --dry-run
```

A dry run plans and debates but moves nothing. Check the log and the report
before your first real run.
