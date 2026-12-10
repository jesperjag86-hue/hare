from fastapi.testclient import TestClient

from dummy_data.questions import question_specs
from main import build_graph
from pipeline.app import AppSettings
from pipeline.llm import RateLimiter
from pipeline.server import create_app
from tests.conftest import get_config


def client() -> TestClient:
    return TestClient(create_app(build_graph, get_config("rules"), AppSettings(), limiter=RateLimiter(0)))


def test_post_a_question_mail_and_get_the_answer():
    spec = question_specs()[0]
    r = client().post("/questions", content=spec.mail().encode(),
                      headers={"Content-Type": "text/plain; charset=utf-8", "X-Filename": "q.txt"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok" and body["question"]["values"]["covered"] == "yes"
    assert body["question"]["mail_path"] == "q.txt"
    assert set(body["steps"]) == {"parse", "policy", "answer", "check"}
    assert len(body["settings"]["hash"]) == 16


def test_refuses_pdfs_other_types_and_empty_mails():
    c = client()
    assert c.post("/questions", content=b"%PDF-1.4", headers={"Content-Type": "text/plain"}).status_code == 400
    assert c.post("/questions", content=b"hi", headers={"Content-Type": "application/pdf"}).status_code == 415
    assert c.post("/questions", content=b"  ", headers={"Content-Type": "text/plain"}).status_code == 400
    assert c.post("/questions", content=b"\xff\xfe", headers={"Content-Type": "text/plain"}).status_code == 400


def test_health():
    assert client().get("/health").json() == {"status": "ok"}
