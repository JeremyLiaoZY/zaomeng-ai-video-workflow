#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
QUEUE="$ROOT/evolution/signals.jsonl"
mkdir -p "$(dirname "$QUEUE")"

python3 /dev/fd/3 "$QUEUE" 3<<'PY'
import datetime, hashlib, json, re, sys, uuid
from pathlib import Path

queue = Path(sys.argv[1])
try:
    payload = json.load(sys.stdin)
except Exception:
    raise SystemExit(0)
prompt = str(payload.get("prompt", ""))
prompt = re.sub(
    r"(?s)## Referenced ChatGPT conversation:.*?(?=\n## My request for Codex:|\Z)",
    "[REFERENCED_CONTEXT_REMOVED]",
    prompt,
)
pattern = r"还是没变|又改我台词|不是这样|不是这个意思|搞错|你错|又错|理解错|弄错|不合理|不对|漏了|漏掉|忘了|没提到|怎么又|怎么还|我说过|提醒过|不是让你|没按|没生效|我的意思是|我是说|其实应该|太长了|漂|变形|不真实|不自然"
match = re.search(pattern, prompt)
if not match:
    raise SystemExit(0)
start = max(0, match.start() - 350)
end = min(len(prompt), match.end() + 650)
excerpt = prompt[start:end]
excerpt = re.sub(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*\S+", r"\1=[REDACTED]", excerpt)
excerpt = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", excerpt)[:1000]
excerpt = re.sub(r"/Users/[^/\s]+/[^\s\"']+", "[REDACTED_LOCAL_PATH]", excerpt)
excerpt = re.sub(r"\s+", " ", excerpt).strip()[:1000]
fingerprint = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()[:20]
record = {
    "signal_id": f"SIG-{uuid.uuid4().hex[:12]}",
    "type": "correction",
    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "source": "user_prompt_submit",
    "excerpt": excerpt,
    "fingerprint": fingerprint,
    "raw_evidence_path": None,
}
with queue.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
PY
exit 0
