"""One way to call the model: the Claude Code CLI in print mode, isolated from local settings.

Every raw answer is saved under results/raw, so `python run.py --replay` rescores without calling
the model again.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

MODEL = os.environ.get("LADDER_MODEL", "sonnet")


def call_model(system: str, user: str, timeout: int = 420) -> dict:
    """Return {"text", "model", "cost_usd"} from one isolated, tool-free model call."""
    exe = shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        raise RuntimeError("Claude Code CLI not found. Install it, or run `python run.py --replay`.")
    env = dict(os.environ, CLAUDE_CODE_DISABLE_CLAUDE_MDS="1")
    last_err = None
    for _ in range(2):
        with tempfile.TemporaryDirectory() as cwd:
            prompt_file = os.path.join(cwd, "system.txt")
            with open(prompt_file, "w", encoding="utf-8") as f:
                f.write(system)
            cmd = [
                exe, "-p",
                "--model", MODEL,
                "--setting-sources", "project",
                "--strict-mcp-config",
                "--tools", "",
                "--no-session-persistence",
                "--output-format", "json",
                "--system-prompt-file", prompt_file,
            ]
            proc = subprocess.run(
                cmd, input=user, capture_output=True, text=True, encoding="utf-8",
                timeout=timeout, cwd=cwd, env=env,
            )
        if proc.returncode == 0:
            events = json.loads(proc.stdout)
            events = events if isinstance(events, list) else [events]
            result = next(e for e in events if e.get("type") == "result")
            model = ",".join(result.get("modelUsage", {})) or MODEL
            return {"text": result["result"], "model": model, "cost_usd": result.get("total_cost_usd", 0.0)}
        last_err = proc.stderr or proc.stdout
    raise RuntimeError(f"model call failed: {last_err[:500]}")


def parse_json(text: str) -> dict:
    """Pull the JSON object out of a model answer (it may wrap it in a code fence)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"no JSON object in answer: {text[:200]}")
    return json.loads(text[start : end + 1])
