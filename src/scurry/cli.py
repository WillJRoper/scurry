#!/usr/bin/env python3
"""scurry: a team of Claude agents that files away a scratch folder (e.g. ~/Downloads).

Phases:
  1. pre-pass (this script): exact duplicates by SHA-256, OS/tool junk
  2. plan: specialist agents per file type investigate items and propose
  3. critique: adversarial critics challenge the plan
  4. defence: the specialists answer each objection (concede or rebut)
  5. judgement: a judge rules on disputes and unifies folder names
  6. execute (this script): mkdir + move, never overwriting or deleting

Agents are read-only. Only this script moves files.

A live dashboard (served on 127.0.0.1) opens in the browser when a run starts;
a static copy is saved as DATE-HHMM-report.html when it ends.

Config: ~/.config/scurry/ (or $XDG_CONFIG_HOME/scurry/)
        config.toml  scratch folder, allowed roots, token lookup
        profile.md   who you are, where things go
        rules.md, roles.md  optional overrides of the built-in prompts
        `scurry --init` copies the examples there.

Usage: scurry [--init] [--dry-run] [--no-gui]
Logs:  ~/Library/Logs/scurry/ (macOS), $XDG_STATE_HOME/scurry/ (Linux)
       DATE.log, DATE-moves.tsv (undo), DATE-HHMM-debate.json, DATE-HHMM-report.html,
       costs.tsv
"""
import argparse
import atexit
import concurrent.futures as cf
import datetime as dt
import filecmp
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import traceback
import webbrowser
from pathlib import Path

HOME = Path.home()
HERE = Path(__file__).resolve().parent  # dashboard.html, prompts/, examples/
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "scurry"
CONFIG = CONFIG_DIR / "config.toml"
CFG = tomllib.loads(CONFIG.read_text()) if CONFIG.exists() else {}
DL = Path(CFG.get("scratch", "~/Downloads")).expanduser()
CAND = DL / "RemovalCandidates"
MACOS = sys.platform == "darwin"
LOGDIR = (HOME / "Library/Logs/scurry" if MACOS else
          Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "scurry")
TODAY = dt.date.today().isoformat()
RUN = f"{dt.datetime.now():%F-%H%M}"  # several runs a day keep separate reports
ROOTS = CFG.get("roots", [])  # relative to HOME; the only places files may go
WORKERS = 4
PARTIAL = (".crdownload", ".download", ".part", ".tmp")
JUNK = {".DS_Store", ".localized", "Thumbs.db", "desktop.ini", "__pycache__",
        ".ipynb_checkpoints", ".ruff_cache"}
COPY_RE = re.compile(r" \(\d+\)(\.[^.]*)?$| copy( \d+)?(\.[^.]*)?$")
KINDS = {
    "text": "out log txt err py c h cpp hpp f90 sh yml yaml json toml ini cfg md rst csv "
            "tsv ics ipynb tex bib html xml sql",
    "documents": "pdf doc docx xls xlsx ppt pptx pages key numbers rtf odt epub",
    "images": "png jpg jpeg heic gif webp avif tif tiff bmp svg ai psd eps",
    "media": "mp4 mov m4v avi mkv webm mp3 m4a wav flac aac ogg",
}
EXT_KIND = {e: k for k, exts in KINDS.items() for e in exts.split()}
BATCH = {"images": 12, "media": 15}  # others: 20

# Read-only commands, bare and by absolute path (permission rules match literally).
# No find/xargs/awk: they can run or delete arbitrary things.
# mdls/textutil are macOS-only, getfattr/md5sum/sha256sum Linux-only; unavailable ones are harmless.
READ_CMDS = ["ls", "file", "mdls", "getfattr -d", "stat", "du", "cmp", "shasum", "md5", "md5sum",
             "sha256sum", "unzip -l",
             "unzip -p", "tar -tf", "tar -tzf", "textutil -convert txt -stdout", "head",
             "tail", "sort", "wc", "grep", "cut", "ffprobe"]
TOOLS = ["Read", "Glob", "Grep"] + [f"Bash({p}{c} *)" for c in READ_CMDS
                                    for p in ("", "/usr/bin/", "/bin/", "/usr/local/bin/",
                                              "/opt/homebrew/bin/")]

STR = {"type": "string"}
ACTION = {"enum": ["move", "candidate"]}
MERGE = {"type": "object", "required": ["from", "to", "reason"],
         "properties": {"from": STR, "to": STR, "reason": STR}}
PLAN_SCHEMA = {"type": "object", "required": ["decisions"], "properties": {"decisions": {
    "type": "array", "items": {"type": "object",
                               "required": ["item", "action", "dest", "confidence", "evidence"],
                               "properties": {"item": STR, "action": ACTION, "dest": STR,
                                              "confidence": {"enum": ["high", "medium", "low"]},
                                              "evidence": STR}}}}}
CRITIQUE_SCHEMA = {"type": "object", "required": ["objections", "folder_merges"], "properties": {
    "objections": {"type": "array", "items": {
        "type": "object", "required": ["item", "proposed_action", "proposed_dest", "argument"],
        "properties": {"item": STR, "proposed_action": ACTION, "proposed_dest": STR,
                       "argument": STR}}},
    "folder_merges": {"type": "array", "items": MERGE}}}
DEFENCE_SCHEMA = {"type": "object", "required": ["responses"], "properties": {"responses": {
    "type": "array", "items": {"type": "object", "required": ["item", "verdict", "argument"],
                               "properties": {"item": STR, "verdict": {"enum": ["concede", "rebut"]},
                                              "argument": STR}}}}}
VERDICT_SCHEMA = {"type": "object", "required": ["changes", "folder_merges"], "properties": {
    "changes": {"type": "array", "items": {
        "type": "object", "required": ["item", "action", "dest", "reason"],
        "properties": {"item": STR, "action": ACTION, "dest": STR, "reason": STR}}},
    "folder_merges": {"type": "array", "items": MERGE}}}

_lock = threading.Lock()
_cost = [0.0]
_logfh = None

# Live run state, served as JSON to the dashboard. Mutate only under _lock.
PHASES = ["prepass", "plan", "critique", "defence", "judge", "execute", "done"]
STATE = {"phases": PHASES, "phase": "prepass", "progress": {"done": 0, "total": 0},
         "started": time.time(), "finished": None, "dry": False, "items": 0, "cost": 0.0,
         "agents": {}, "agent_history": [], "events": [], "decisions": {}, "objections": {},
         "defences": {}, "plan": None, "verdict": None, "results": [], "report": None}
_agent_seq = iter(range(1 << 30))
_final_served = threading.Event()  # a dashboard has fetched the finished state


def log(msg):
    with _lock:
        print(msg, flush=True)
        _logfh.write(msg + "\n")
        _logfh.flush()
        STATE["events"] = STATE["events"][-400:] + [{"t": time.time(), "msg": msg}]


def publish(**kv):
    """Snapshot values into STATE (deep copy, so later mutation can't race the server)."""
    snap = json.loads(json.dumps(kv))
    with _lock:
        STATE.update(snap)


def set_phase(name, total=0):
    with _lock:
        STATE["phase"] = name
        STATE["progress"] = {"done": 0, "total": total}


def add_total(n):
    with _lock:
        STATE["progress"]["total"] += n


def tick():
    with _lock:
        STATE["progress"]["done"] += 1


def tilde(p):
    return str(p).replace(str(HOME), "~", 1)


def norm_dest(d):
    d = (d or "").strip().rstrip("/")
    return tilde(d) if d.startswith(str(HOME)) else d


def claude(prompt, schema, budget, tag):
    """One headless, read-only agent run; returns its structured output or None."""
    key = f"{tag}#{next(_agent_seq)}"
    with _lock:
        STATE["agents"][key] = {"tag": tag, "started": time.time()}
    out, cost = None, 0.0
    try:
        out, cost = _claude(prompt, schema, budget, tag)
        return out
    finally:
        with _lock:
            a = STATE["agents"].pop(key)
            _cost[0] += cost
            STATE["cost"] = round(_cost[0], 2)
            STATE["agent_history"].append({"tag": tag, "secs": round(time.time() - a["started"]),
                                           "cost": round(cost, 2), "ok": out is not None})
            STATE["progress"]["done"] += 1


def _claude(prompt, schema, budget, tag):
    cmd = ["claude", "-p", "--model", "sonnet", "--permission-mode", "dontAsk",
           "--allowedTools", *TOOLS,
           "--disallowedTools", "Write", "Edit", "Bash(rm *)", "Bash(mv *)",
           "--json-schema", json.dumps(schema), "--max-budget-usd", str(budget),
           "--no-session-persistence", "--output-format", "json"]
    for attempt in range(3):
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=HOME,
                               timeout=3600)
            out = json.loads(r.stdout)
            break
        except OSError as e:  # e.g. claude auto-updating mid-run: binary briefly invalid
            log(f"AGENT RETRY [{tag}]: {e}")
            time.sleep(60)
        except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
            log(f"AGENT FAILED [{tag}]: {type(e).__name__}")
            return None, 0.0
    else:
        log(f"AGENT FAILED [{tag}]: could not start claude")
        return None, 0.0
    for d in out.get("permission_denials") or []:
        log(f"DENIED [{tag}]: {(d.get('tool_input') or {}).get('command') or d.get('tool_name')}")
    if out.get("structured_output") is None:
        log(f"AGENT FAILED [{tag}]: {out.get('subtype')} {str(out.get('result'))[:200]}")
    return out.get("structured_output"), out.get("total_cost_usd") or 0.0


def parallel(fn, jobs):
    """Run fn over jobs WORKERS at a time, yielding results in order as they complete."""
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        yield from ex.map(fn, jobs)


# --- 1. pre-pass ---------------------------------------------------------------------

def collect():
    cutoff = time.time() - 86400
    out = []
    for p in sorted(DL.iterdir()):
        if p == CAND or p.name.startswith("~$") or p.name.endswith(PARTIAL):
            continue
        try:
            if p.lstat().st_mtime < cutoff:
                out.append(p)
        except OSError:
            pass
    return out


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def kind(p):
    return "bundles" if p.is_dir() else EXT_KIND.get(p.suffix.lower().lstrip("."), "bundles")


def prepass(paths):
    decided = {}

    def cand(p, why):
        decided[p.name] = dict(item=p.name, action="candidate", dest="", confidence="high",
                               evidence=why, by="script", kind=kind(p))

    for p in paths:
        if p.name in JUNK or (p.is_file() and not p.is_symlink() and p.stat().st_size == 0):
            cand(p, "OS/tool junk or empty file")
    groups = {}
    for p in paths:
        if p.name not in decided and p.is_file() and not p.is_symlink():
            try:
                groups.setdefault(sha256(p), []).append(p)
            except OSError:  # e.g. com.apple.macl-restricted files
                pass
    for g in groups.values():
        keep = min(g, key=lambda p: (bool(COPY_RE.search(p.name)), len(p.name), p.name))
        for p in g:
            if p != keep:
                cand(p, f"identical content to {keep.name}")
    return decided


def folder_map():
    skip = {"node_modules", "__pycache__", "build", "dist"}

    def subdirs(d):
        try:
            return sorted(e for e in d.iterdir() if e.is_dir() and not e.name.startswith(".")
                          and e.name not in skip and not e.name.endswith(".egg-info"))
        except OSError:
            return []

    out = []
    for r in ROOTS:
        if (HOME / r).is_dir():
            out.append(tilde(HOME / r))
            for d in subdirs(HOME / r):
                out += [tilde(d)] + [tilde(e) for e in subdirs(d)]
    return "\n".join(out)


def describe(p):
    st = p.stat()
    size = "folder" if p.is_dir() else f"{st.st_size} bytes"
    return f'"{p}"\t{size}\tmodified {dt.date.fromtimestamp(st.st_mtime)}'


def table(decisions):
    return "\n".join(f"{n}\t{d['action']}\t{d['dest']}\t{d['confidence']}\t{d['by']}\t{d['evidence']}"
                     for n, d in sorted(decisions.items()))


# --- 2. plan -------------------------------------------------------------------------

def plan(paths, R, ctx, decisions):
    by_kind = {}
    for p in paths:
        by_kind.setdefault(kind(p), []).append(p)
    jobs = [(k, ps[i:i + BATCH.get(k, 20)]) for k, ps in by_kind.items()
            for i in range(0, len(ps), BATCH.get(k, 20))]

    def run(job):
        k, ps = job
        prompt = (f"{R['rules']}\n\n{R['specialist-' + k]}\n\n{R['planner']}\n\n{ctx}\n\n"
                  f"## Your items (path, size, modified)\n" + "\n".join(map(describe, ps)))
        return k, ps, (claude(prompt, PLAN_SCHEMA, 3, f"plan:{k}") or {}).get("decisions", [])

    set_phase("plan")
    for _ in range(2):  # second pass retries items an agent skipped
        add_total(len(jobs))
        for k, ps, ds in parallel(run, jobs):
            names = {p.name for p in ps}
            for d in ds:
                n = Path(d["item"]).name
                if n in names:
                    decisions[n] = {**d, "item": n, "dest": norm_dest(d["dest"]),
                                    "kind": k, "by": f"{k} specialist"}
            publish(decisions=decisions)
        jobs = [(k, [p for p in ps if p.name not in decisions]) for k, ps in jobs]
        jobs = [j for j in jobs if j[1]]
        if not jobs:
            break


# --- 3-5. debate ---------------------------------------------------------------------

def critic_areas(n=3):
    """Split the roots, in config order, into n areas with one critic each."""
    k = -(-len(ROOTS) // n)
    groups = [ROOTS[i:i + k] for i in range(0, len(ROOTS), k)]
    areas = {"/".join(g).lower(): ", ".join(f"~/{r}" for r in g) for g in groups}
    areas[list(areas)[-1]] += ", and RemovalCandidates"
    return areas


def debate(decisions, R, ctx):
    areas = critic_areas() if len(decisions) > 100 else {"all": "every destination"}

    def critic(area):
        prompt = (f"{R['rules']}\n\n{R['critic']}\n\nYour area: items proposed for {areas[area]}, "
                  f"plus any item anywhere that you think belongs in your area.\n\n{ctx}\n\n"
                  f"## Proposed plan (item, action, destination, confidence, decided by, evidence)\n"
                  f"{table(decisions)}")
        return claude(prompt, CRITIQUE_SCHEMA, 5, f"critic:{area}") or {}

    objections, merges = {}, []
    set_phase("critique", len(areas))
    for res in parallel(critic, list(areas)):
        for o in res.get("objections", []):
            n = Path(o["item"]).name
            if n in decisions:
                objections.setdefault(n, []).append(
                    {**o, "proposed_dest": norm_dest(o["proposed_dest"])})
        merges += res.get("folder_merges", [])
        publish(objections=objections)

    # Each specialist answers the objections to its own decisions.
    by_kind = {}
    for n in objections:
        by_kind.setdefault(decisions[n]["kind"], []).append(n)
    jobs = [(k, ns[i:i + 25]) for k, ns in by_kind.items() for i in range(0, len(ns), 25)]

    def defend(job):
        k, ns = job
        cases = "\n\n".join(
            f'### "{DL / n}"\nYour decision: {decisions[n]["action"]} -> {decisions[n]["dest"]} '
            f'({decisions[n]["evidence"]})\n' +
            "\n".join(f'Objection: {o["proposed_action"]} -> {o["proposed_dest"]}: {o["argument"]}'
                      for o in objections[n]) for n in ns)
        prompt = (f"{R['rules']}\n\n{R['specialist-' + k]}\n\n{R['defender']}\n\n{ctx}\n\n"
                  f"## Objections to answer\n{cases}")
        return (claude(prompt, DEFENCE_SCHEMA, 3, f"defend:{k}") or {}).get("responses", [])

    defences = {}
    set_phase("defence", len(jobs))
    for rs in parallel(defend, jobs):
        for r in rs:
            defences[Path(r["item"]).name] = r
        publish(defences=defences)

    verdict = {"changes": [], "folder_merges": []}
    set_phase("judge", 1 if (objections or merges) else 0)
    if objections or merges:
        cases = "\n\n".join(
            f"### {n}\nOriginal: {d['action']} -> {d['dest']} ({d['evidence']})\n" +
            "\n".join(f'Critic: {o["proposed_action"]} -> {o["proposed_dest"]}: {o["argument"]}'
                      for o in objections[n]) +
            (f"\nDefender {defences[n]['verdict']}s: {defences[n]['argument']}"
             if n in defences else "\nDefender: no reply")
            for n, d in sorted(decisions.items()) if n in objections)
        proposed = "\n".join(f'{m["from"]} -> {m["to"]}: {m["reason"]}' for m in merges)
        prompt = (f"{R['rules']}\n\n{R['judge']}\n\n{ctx}\n\n"
                  f"## Full plan (item, action, destination, confidence, decided by, evidence)\n"
                  f"{table(decisions)}\n\n## Disputes\n{cases}\n\n"
                  f"## Folder merges proposed by critics\n{proposed}")
        verdict = claude(prompt, VERDICT_SCHEMA, 5, "judge") or verdict
    publish(verdict=verdict)
    return objections, defences, merges, verdict


def apply_verdict(decisions, verdict):
    for c in verdict.get("changes", []):
        n = Path(c["item"]).name
        if n in decisions:
            d = decisions[n]
            d["evidence"] += f" [judge, was {d['action']} -> {d['dest']}: {c['reason']}]"
            d.update(action=c["action"], dest=norm_dest(c["dest"]), by="judge")
    merges = sorted(verdict.get("folder_merges", []), key=lambda m: -len(norm_dest(m["from"])))
    for d in decisions.values():
        for m in merges:
            f, t = norm_dest(m["from"]), norm_dest(m["to"])
            if d["dest"] == f or d["dest"].startswith(f + "/"):
                d["dest"] = t + d["dest"][len(f):]
                break


# --- 6. execute ----------------------------------------------------------------------

def allowed_dir(dest):
    p = Path(os.path.normpath(os.path.expanduser(dest)))
    return p if any(p == HOME / r or HOME / r in p.parents for r in ROOTS) else None


def execute(decisions, dry):
    moves = LOGDIR / f"{TODAY}-moves.tsv"
    set_phase("execute", len(decisions))
    for n, d in sorted(decisions.items(), key=lambda kv: (kv[1]["action"], kv[1]["dest"], kv[0])):
        tick()
        src = DL / n
        if not src.exists() and not src.is_symlink():
            continue
        dst = CAND if d["action"] == "candidate" else allowed_dir(d["dest"])
        if dst is None:
            log(f"UNDECIDED {n} | destination outside allowed roots: {d['dest']}")
            continue
        tgt = dst / n
        try:
            same = tgt.exists() and src.is_file() and tgt.is_file() and filecmp.cmp(src, tgt, shallow=False)
        except OSError as e:
            log(f"UNDECIDED {n} | unreadable ({e.strerror}); handle by hand")
            continue
        if same:
            d["evidence"] += f" [identical copy already in {tilde(dst)}]"
            dst, tgt = CAND, CAND / n
        if tgt.exists():
            tgt = dst / f"{Path(n).stem} (from {DL.name} {TODAY}){Path(n).suffix}"
        if tgt.exists():
            log(f"UNDECIDED {n} | name clash at {tilde(tgt)}")
            continue
        verb = "CANDIDATE" if dst == CAND else "MOVED"
        if not dry:
            try:
                dst.mkdir(parents=True, exist_ok=True)
                shutil.move(src, tgt)
            except OSError as e:
                log(f"UNDECIDED {n} | move failed ({e.strerror})")
                continue
            with open(moves, "a") as f:
                f.write(f"{src}\t{tgt}\n")
        log(f"{verb} {n} -> {tilde(tgt.parent)} | {d['confidence']} | {d['by']} | {d['evidence']}")
        with _lock:
            STATE["results"].append({"verb": verb, "item": n, "dest": tilde(tgt.parent),
                                     "confidence": d["confidence"], "by": d["by"]})


def main():
    global _logfh
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--init", action="store_true",
                    help=f"create example config.toml and profile.md in {CONFIG_DIR}")
    ap.add_argument("--dry-run", action="store_true", help="plan and debate, move nothing")
    ap.add_argument("--no-gui", action="store_true", help="don't open the live dashboard")
    args = ap.parse_args()
    if args.init:
        return init()
    missing = [str(p) for p in (CONFIG, CONFIG_DIR / "profile.md") if not p.exists()]
    if missing:
        sys.exit(f"scurry: missing {', '.join(missing)}. Run `scurry --init` and edit them.")
    if not ROOTS:
        sys.exit(f"scurry: no roots in {CONFIG}; nowhere to file things.")

    # Schedulers (launchd, systemd, cron) start with a bare PATH; add where claude usually lives.
    os.environ["PATH"] = os.pathsep.join([str(HOME / ".local/bin"), "/opt/homebrew/bin",
                                          "/usr/local/bin", os.environ.get("PATH") or "/usr/bin:/bin"])
    load_token()

    LOGDIR.mkdir(parents=True, exist_ok=True)
    CAND.mkdir(exist_ok=True)
    _logfh = open(LOGDIR / f"{TODAY}.log", "a")
    paths = collect()

    def record_cost():  # runs even if the pipeline crashes; date, mode, items, est. USD
        with open(LOGDIR / "costs.tsv", "a") as f:
            f.write(f"{dt.datetime.now():%F %T}\t{'dry' if args.dry_run else 'real'}\t"
                    f"{len(paths)}\t{_cost[0]:.2f}\n")
    atexit.register(record_cost)
    log(f"=== {dt.datetime.now():%F %T} {'DRY RUN ' if args.dry_run else ''}{len(paths)} items")
    if not paths:
        return
    publish(dry=args.dry_run, items=len(paths), report=str(LOGDIR / f"{RUN}-report.html"))
    if not args.no_gui:
        start_dashboard()
    try:
        run(paths, args.dry_run)
    except BaseException:
        log("RUN FAILED\n" + traceback.format_exc())
        set_phase("failed")
        raise
    finally:
        save_report()
        if not args.no_gui:  # let an open dashboard see the end before the server dies with us
            _final_served.wait(10)


def prompt_file(name):
    """A prompt from the config folder if the user overrides it, else the built-in one."""
    p = CONFIG_DIR / name
    return (p if p.exists() else HERE / "prompts" / name).read_text()


def init():
    """Copy the example config and profile into the config folder, never overwriting."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("config.toml", "profile.md"):
        dst = CONFIG_DIR / name
        if dst.exists():
            print(f"exists, left alone: {dst}")
        else:
            shutil.copy(HERE / "examples" / name, dst)
            print(f"created: {dst}")
    print("Edit both before your first run, then try `scurry --dry-run`.")


def load_token():
    """Long-lived token from `claude setup-token` (interactive logins expire), read from the
    macOS Keychain or the Linux Secret Service. An already-set CLAUDE_CODE_OAUTH_TOKEN wins."""
    svc = CFG.get("keychain_service")
    if not svc or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return
    cmd = (["security", "find-generic-password", "-s", svc, "-w"] if MACOS
           else ["secret-tool", "lookup", "service", svc])
    try:
        tok = subprocess.run(cmd, capture_output=True, text=True)
    except OSError:  # secret-tool not installed
        return
    if tok.returncode == 0 and tok.stdout.strip():
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = tok.stdout.strip()


def run(paths, dry):
    osname = "macOS" if MACOS else "Linux" if sys.platform.startswith("linux") else sys.platform
    R = {"rules": prompt_file("rules.md").replace("{scratch}", tilde(DL))
                  .replace("{os}", osname)
                  + "\n\n" + (CONFIG_DIR / "profile.md").read_text()}
    parts = re.split(r"^## (\S+)\s*$", prompt_file("roles.md"), flags=re.M)
    R.update({parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)})
    ctx = f"## Existing folders\n{folder_map()}"

    decisions = prepass(paths)
    publish(decisions=decisions)
    plan([p for p in paths if p.name not in decisions], R, ctx, decisions)
    for p in paths:
        if p.name not in decisions:
            log(f"UNDECIDED {p.name} | no agent returned a decision; retried next run")
    objections, defences, merges, verdict = debate(decisions, R, ctx)
    for n in sorted(objections):
        reply = defences.get(n, {}).get("verdict", "no reply")
        log(f"DEBATE {n} | {decisions[n]['action']} -> {decisions[n]['dest']} | "
            f"{len(objections[n])} objection(s), defender: {reply}")
    before = json.loads(json.dumps(decisions))
    publish(plan=before)
    apply_verdict(decisions, verdict)
    (LOGDIR / f"{RUN}-debate.json").write_text(json.dumps(
        {"plan": before, "objections": objections, "defences": defences,
         "proposed_merges": merges, "verdict": verdict, "final": decisions}, indent=1))
    publish(decisions=decisions)
    execute(decisions, dry)
    set_phase("done")
    log(f"=== done, ~${_cost[0]:.2f} of usage, {len(objections)} disputed, "
        f"{len(verdict.get('changes', []))} changed by judge, "
        f"{len(verdict.get('folder_merges', []))} folder merges")


# --- dashboard ------------------------------------------------------------------------

class Dashboard(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        final = False
        if self.path.startswith("/status"):
            with _lock:
                body, ctype = json.dumps(STATE).encode(), "application/json"
                final = STATE["phase"] in ("done", "failed")
        else:
            body, ctype = (HERE / "dashboard.html").read_bytes(), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        if final:
            _final_served.set()

    def log_message(self, *args):
        pass


def start_dashboard():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Dashboard)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/"
    log(f"dashboard: {url}")
    webbrowser.open(url)


def save_report():
    """Freeze the final state into a self-contained HTML copy of the dashboard."""
    path = LOGDIR / f"{RUN}-report.html"
    with _lock:
        STATE["finished"] = time.time()
        STATE["report"] = str(path)
        state = json.dumps(STATE).replace("</", "<\\/")
    html = (HERE / "dashboard.html").read_text()
    path.write_text(html.replace("<!--STATE-->", f"<script>window.__STATE__ = {state};</script>"))
    log(f"report: {path}")


if __name__ == "__main__":
    main()
