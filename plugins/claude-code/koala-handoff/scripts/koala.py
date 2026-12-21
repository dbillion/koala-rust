import json, os, re, subprocess, sys, tempfile

WINDOW = int(os.environ.get("KOALA_CONTEXT_WINDOW", "200000"))
LEVELS = [float(x) for x in os.environ.get("KOALA_THRESHOLDS", "0.65,0.80").split(",")]

def project(cwd):
    try:
        cwd = subprocess.check_output(["git", "-C", cwd, "rev-parse", "--show-toplevel"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        pass
    return os.environ.get("KOALA_PROJECT") or os.path.basename(cwd) or "default"

def entries(path):
    out = []
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("subtype") == "compact_boundary":
                    out = []
                elif not e.get("isSidechain"):
                    out.append(e)
    except OSError:
        pass
    return out

def blocks(e):
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c or []

def used(es):
    for e in reversed(es):
        u = (e.get("message") or {}).get("usage")
        if u:
            return sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
    return 0

def say(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))

def clean(s):
    s = re.sub(r"(?i)(api[_-]?key|token|secret|password|authorization)(\W+)(bearer\s+)?\S+", r"\1\2<redacted>", s)
    s = re.sub(r"\b(sk-|ghp_|github_pat_|AKIA)[\w-]{8,}", "<redacted>", s)
    return s[:300]

def call(tool, args):
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "koala-handoff", "version": "0.1.0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": args}},
    ]
    env = dict(os.environ)
    env.setdefault("KOALA_STATE_DIR", os.path.expanduser("~/.koala"))
    p = subprocess.Popen([os.path.expanduser("~/.cargo/bin/koala-rust"), "--serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    try:
        for m in msgs:
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
            while "id" in m:
                line = p.stdout.readline()
                if not line:
                    raise RuntimeError("koala-rust closed the connection")
                r = json.loads(line)
                if r.get("id") == m["id"]:
                    break
        if "error" in r or r["result"].get("isError"):
            raise RuntimeError(json.dumps(r)[:500])
        return r["result"]
    finally:
        p.kill()

def main(mode):
    d = json.load(sys.stdin)
    name = project(d.get("cwd") or os.getcwd())
    mark = os.path.join(tempfile.gettempdir(), "koala-%s-%s" % (os.getuid(), d.get("session_id", "x")))
    if mode == "start":
        if os.path.exists(mark):
            os.remove(mark)
        say("SessionStart", "Koala project: %s. Before working, use the koala-handoff skill: load prior context and lessons, then record decisions, successes, failures and retries as you go." % name)
        return
    es = entries(d.get("transcript_path", ""))
    if mode == "watch":
        frac = used(es) / WINDOW
        level = sum(frac >= x for x in LEVELS)
        try:
            seen = int(open(mark).read())
        except (OSError, ValueError):
            seen = 0
        if level > seen:
            with open(mark, "w") as f:
                f.write(str(level))
            urgent = "Stop new work and hand off now." if level > 1 else "Hand off now, then continue."
            say(d.get("hook_event_name", "PostToolUse"), "Context is about %d%% full. %s Follow the Handoff section of the koala-handoff skill for project %s." % (frac * 100, urgent, name))
        return
    asked, files, fails, saved = "", [], [], False
    for e in es:
        for b in blocks(e):
            kind = b.get("type")
            if e.get("type") == "user" and kind == "text" and not e.get("isMeta"):
                asked = b["text"]
            elif kind == "tool_use":
                saved = saved or b["name"].endswith("create_handoff")
                f = b.get("input", {}).get("file_path")
                if f and b["name"] in ("Edit", "Write", "MultiEdit") and f not in files:
                    files.append(f)
            elif kind == "tool_result" and b.get("is_error"):
                fails.append(clean(json.dumps(b.get("content"))))
    if not saved:
        call("create_handoff", {"project": name,
            "summary": "AUTOMATIC snapshot before compaction (not written by the agent, unverified).\nLast request: %s\nFiles edited: %s\nRecent tool errors: %s" % (clean(asked), ", ".join(files[-20:]) or "none", " | ".join(fails[-5:]) or "none"),
            "next_step": "Check the files above against the last request, then continue."})
    if os.path.exists(mark):
        os.remove(mark)

try:
    main(sys.argv[1])
except Exception as e:
    print("koala-handoff: %s" % e, file=sys.stderr)
    sys.exit(1)
