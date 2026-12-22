"""What a trial may reach: the model the entry names, through the endpoint the evaluator gives, and the
evaluator's own socket and app servers. No other model, host or provider-hosted tool."""

import importlib.util
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT.parent / "ple-official"
NETWORK = re.compile(
    r"\b(?:urllib\.request|http\.client|import requests|import httpx\w*|aiohttp|socket\.create_connection"
    r"|urlopen|websockets\.connect|AsyncOpenAI|OpenAI\(|genai|anthropic)\b"
)
OFFLINE = {"ple/replay.py"}  # the record/replay transport for tests: it answers from a file, never a host
NAMESPACES = ("http://schemas.openxmlformats.org", "http://www.w3.org", "http://purl.org")
URL = re.compile(r"https?://[^\s\"'<>)\]]+")


def harness_files():
    for folder in ("ple", "workstation", "toolbelt"):
        yield from sorted((ROOT / folder).rglob("*.py"))


def test_a_trial_calls_no_host_but_the_model_and_the_evaluator():
    calls, urls = [], []
    for path in harness_files():
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text()
        if rel not in OFFLINE:
            calls += [f"{rel}: {m.group(0)}" for m in NETWORK.finditer(text)]
        urls += [f"{rel}: {u}" for u in URL.findall(text) if not u.startswith(NAMESPACES)]
    assert calls == [] and urls == []
    serve = (ROOT / "serve.py").read_text()
    assert serve.count("openai.AsyncOpenAI(") == 1  # the one model client
    assert 'base_url=os.environ.get("MODEL_BASE_URL")' in serve  # the endpoint the evaluator gives


@pytest.mark.skipif(not (KIT / "kit" / "models.py").exists(), reason="the official kit is not checked out beside")
def test_the_entry_names_a_sponsored_model():
    spec = importlib.util.spec_from_file_location("kit_models", KIT / "kit" / "models.py")
    models = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = models  # its dataclasses look themselves up there
    try:
        spec.loader.exec_module(models)
    except ImportError as exc:
        pytest.skip(f"the kit's models module needs {exc.name}")
    provider, _, name = yaml.safe_load((ROOT / "submission.yaml").read_text())["model_api"].partition("/")
    assert provider == "google-cloud" and name in models.GOOGLE_CLOUD


def test_the_stand_in_model_answers_the_kits_probe():
    import json
    import threading
    import urllib.request

    from devtools.stub_model import serve
    from tests.helpers import free_port

    port = free_port()
    server = serve("127.0.0.1", port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        body = {"model": "gemini-4-neon", "messages": [{"role": "user", "content": "Reply with the word OK."}]}
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            assert json.loads(r.read())["choices"][0]["message"]["content"] == "OK"
    finally:
        server.shutdown()


def test_the_kit_check_runs_before_a_merge():
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "kit.yml").read_text())
    triggers = workflow[True]  # YAML reads the bare key `on` as true
    assert "main" in triggers["pull_request"]["branches"] and "main" in triggers["push"]["branches"]
