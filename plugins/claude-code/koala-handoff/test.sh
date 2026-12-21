#!/usr/bin/env bash
cd "$(dirname "$0")" || exit
T=$(mktemp -d); export KOALA_STATE_DIR="$T/state" KOALA_PROJECT=plugin-test
cat > $T/t.jsonl <<'J'
{"type":"user","message":{"content":"fix the build, password=hunter2"}}
{"type":"assistant","message":{"usage":{"input_tokens":170000},"content":[{"type":"tool_use","name":"Edit","input":{"file_path":"/x/main.rs"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","is_error":true,"content":"cargo: error E0382"}]}}
J
J="{\"session_id\":\"t$$\",\"cwd\":\"$T\",\"transcript_path\":\"$T/t.jsonl\",\"hook_event_name\":\"PostToolUse\"}"
echo "--watch"; echo "$J" | python3 scripts/koala.py watch
echo "--watch again (expect nothing)"; echo "$J" | python3 scripts/koala.py watch
echo "--compact"; time (echo "$J" | python3 scripts/koala.py compact; echo "exit $?")
echo "--readback"; python3 -c 'import sys;sys.argv=["x","none"];import io;sys.stdin=io.StringIO("{}")
src=open("scripts/koala.py").read().split("\ntry:\n    main")[0];exec(src);print(json.dumps(call("get_project_context",{"project":"plugin-test"}))[:900])'
rm -rf "$T"
