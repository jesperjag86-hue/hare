from __future__ import annotations

import json
import shutil
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import hyperparams
from hyperparams import PipelineConfig
from main import build_graph, question_graph
from pipeline import app
from pipeline.cache import Cache
from pipeline.llm import RateLimiter
from pipeline.runtime import Runtime


def unlimited(cfg: PipelineConfig) -> PipelineConfig:
    """cfg without the LLM rate limit: the mocked API answers instantly."""
    return replace(cfg, run=replace(cfg.run, llm_requests_per_minute={}, llm_default_requests_per_minute=0))


def get_config(provider: str | None = None) -> PipelineConfig:
    """The configuration in hyperparams.py for tests, without the LLM rate limit; with
    provider="rules" the answer step needs no model at all."""
    cfg = unlimited(hyperparams.PipelineConfig())
    return replace(cfg, answer=replace(cfg.answer, provider=provider)) if provider else cfg


def run_pipeline(cfg: PipelineConfig, **kwargs) -> dict:
    """Build main.build_graph for cfg and run it."""
    return app.run(build_graph, cfg, **kwargs)


def run_one(mail: Path, cfg: PipelineConfig, tmp_path: Path) -> dict:
    """Run the per-question graph on one mail and return its handoff payload."""
    graph = question_graph(cfg)
    rt = Runtime(cache=Cache(tmp_path / ".cache"), limiter=RateLimiter(0))
    run_dir = tmp_path / ".run" / "r"
    graph.invoke(
        {"mail_path": str(mail), "customer": mail.parent.name, "run_dir": str(run_dir)},
        config={"configurable": {"runtime": rt}},
    )
    return json.loads((run_dir / mail.parent.name / mail.stem / "handoff.json").read_text())


class GeminiAPIMock:
    """Mock for ``google.genai.Client``: ``client.models.generate_content`` answers like
    Gemini would, with the no-AI reader's answer for the question in the prompt (so the
    mock is right exactly where the rules are). Everything else, GeminiLLM included,
    runs for real. ``calls`` holds each request's kwargs."""

    def __init__(self):
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        self.reply_override: dict | None = None
        self.client_class = mock.MagicMock(name="genai.Client")
        self.client_class.return_value.models.generate_content.side_effect = self.generate_content

    def generate_content(self, *, model, contents, config=None):
        from dummy_data.questions import question_specs
        from pipeline.nodes.answer import RuleWords, answer_by_rules
        from pipeline.nodes.parse import parse_mail
        from pipeline.nodes.policy import find_policy

        with self._lock:
            self.calls.append({"model": model, "contents": contents, "config": config})
        spec = next((s for s in question_specs() if s.body.strip() in contents), None)
        if spec is None:
            raise AssertionError("Gemini mock: the prompt contains none of the sample questions")
        parsed = parse_mail(spec.mail().encode(), hyperparams.ParseParams()).result
        found = find_policy(parsed, hyperparams.PolicyParams()).result
        reply = self.reply_override or answer_by_rules(found, RuleWords())
        usage = SimpleNamespace(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=0)
        return SimpleNamespace(text=json.dumps(reply), usage_metadata=usage, prompt_feedback=None)


@pytest.fixture
def mock_gemini(monkeypatch):
    """Mock the Gemini SDK for this test: no network, no real key."""
    api = GeminiAPIMock()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("google.genai.Client", api.client_class)
    return api


@pytest.fixture(autouse=True)
def no_api_keys(monkeypatch):
    """Tests never reach Claude or Gemini: without keys the real clients refuse to start."""
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]  # the project root (backend/tests/conftest.py)


@pytest.fixture(scope="session")
def sample_data(tmp_path_factory) -> Path:
    """The sample question mails, generated once per test session (.data/ is not in git)."""
    from dummy_data import make_all

    data = tmp_path_factory.mktemp("sample_data")
    make_all(data)
    return data


@pytest.fixture
def workdir(tmp_path, sample_data):
    """A copy of the sample questions plus empty .run and .cache."""
    data = tmp_path / ".data"
    shutil.copytree(sample_data, data)
    return {"data": data, "runs": tmp_path / ".run", "cache": tmp_path / ".cache", "root": tmp_path}
