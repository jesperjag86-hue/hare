"""The service (service/, with database/ and integrations/): HARE inside Horizon. A fake pipeline and a fake Horizon:
no API is called, nothing leaves the test."""

from __future__ import annotations

import json
import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from integrations.horizon import HttpAnswer
from integrations.pipeline import PipelineDown, ReadFailed, result_line
from service.api import create_service
from service.settings import RunServiceSettings

MAIL = b"From: Mette Larsen <mette.larsen@kunde.test>\nSubject: Am I covered?\n\nMy washing machine leaked.\n"
READY = "Mette Larsen: covered (§4.2 Water damage). Draft reply ready to check and send."
REPLY = "Dear Mette Larsen,\n\nYes, this is covered (§4.2).\n\nKind regards, Customer Service"


def answer(status="ok", problems=(), **values):
    vals = dict(sender="Mette Larsen", email="mette.larsen@kunde.test", subject="Am I covered?",
                customer="Mette Larsen", policy_number="H-204518", product="Home contents insurance",
                currency="DKK", policy_clauses=["§4.2 Water damage", "§4.5 Groundwater and rising damp"],
                question="Am I covered?", covered="yes", clauses=["§4.2 Water damage"], deductible=2500.0,
                reply=REPLY, issues=[], complete=True)
    vals.update(values)
    return {
        "status": status,
        "question": {"customer": "", "mail_path": "q.txt", "status": status, "values": vals, "warnings": [],
                     "nodes": {}},
        "steps": {"parse": {"status": "ok"}, "policy": {"status": "ok"}, "answer": {"status": "ok"},
                  "check": {"status": "ok"}},
        "problems": list(problems),
        "settings": {"hash": "1a2b3c4d5e6f7a8b", "params": {}},
    }


class FakePipeline:
    """Answers each read with the next answer (the last one repeats); records the file names."""

    def __init__(self, *answers):
        self.answers = list(answers) or [answer()]
        self.read_names: list[str] = []

    def __call__(self, mail, file_name):
        self.read_names.append(file_name)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


class FakeHorizon:
    """Records the updates and answers like Horizon, with the card's number (shortId)."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.down = False
        self.cards: dict[str, str] = {}

    def __call__(self, method, url, body, api_key):
        if self.down:
            raise ConnectionError("Horizon is down")
        assert api_key == "hz_hare"
        self.calls.append((method, url, body))
        external_id = body.get("externalId") or url.rsplit("/", 1)[-1]
        if method == "GET" and external_id not in self.cards:
            return HttpAnswer(404, '{"error": "Task not found"}')
        short = self.cards.setdefault(external_id, f"c{len(self.cards) + 1:03d}")
        return HttpAnswer(201 if method == "POST" else 200, json.dumps({"externalId": external_id, "shortId": short}))

    def updates(self, run_id):
        return [c[2] for c in self.calls if c[1].endswith(f"/api/v1/tasks/{run_id}")]


def settings(tmp_path: Path, **kw) -> RunServiceSettings:
    values = dict(
        database_url=f"sqlite:///{tmp_path}/data/runs.db",
        public_url="http://hare.test",
        horizon_url="http://horizon.test",
        horizon_api_key="hz_hare",
        horizon_public_url="http://board.test",
        inbox_token="secret",
        demo_mode=True,
        demo_control_token="demo",
        retry_seconds=(0,),
    )
    return RunServiceSettings(**{**values, **kw})


def multipart(files: list[tuple[str, bytes]], note: dict) -> tuple[bytes, str]:
    """How Horizon's mail handler builds its POST /inbox body."""
    boundary = f"----horizon{secrets.token_hex(12)}"
    out = b""
    for name, data in files:
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
                f"Content-Type: text/plain\r\n\r\n").encode() + data + b"\r\n"
    out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"note\"\r\n"
            f"Content-Type: application/json\r\n\r\n").encode() + json.dumps(note).encode() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


def note(mail_id="m7", subject="Am I covered? Water damage"):
    return {"mail_id": mail_id, "from": "Mette Larsen <mette.larsen@kunde.test>", "subject": subject,
            "url": f"http://mail.test/mails/{mail_id}"}


def deliver(client, files, the_note=None, token="secret"):
    body, content_type = multipart(files, the_note or note())
    return client.post("/inbox", content=body, headers={"Content-Type": content_type, "Authorization": f"Bearer {token}"})


@pytest.fixture
def hare(tmp_path):
    horizon, pipeline = FakeHorizon(), FakePipeline()
    api = create_service(settings(tmp_path), read=pipeline, send=horizon, start_worker=False)
    with TestClient(api) as client:
        yield client, api.state, horizon, pipeline


def only_run(client) -> dict:
    (run,) = client.get("/api/runs").json()["runs"]
    return client.get(f"/api/runs/{run['id']}").json()


def test_a_question_gets_a_card_titled_by_its_subject_and_moves_to_ready(hare):
    client, state, horizon, pipeline = hare
    assert deliver(client, [("question_mette.txt", MAIL)]).json() == {"ok": True, "placed": ["question_mette.txt"]}
    state.worker.run_once(wait=True)
    run = only_run(client)
    assert run["title"] == "Am I covered? Water damage" and run["file_name"] == "question_mette.txt"
    assert pipeline.read_names == ["question_mette.txt"]
    assert run["status"] == "READY" and run["status_label"] == "Ready to send"
    assert run["card_line"] == READY and run["task_short_id"] == "c001"
    post, running, ready = horizon.calls[0][2], *horizon.updates(run["id"])
    assert post["status"] == "STAGED" and post["mailTask"] == "mail-m7" and post["title"] == run["title"]
    assert post["description"].startswith("Answer the customer's coverage question")
    assert running == {"status": "RUNNING"}
    assert ready == {"status": "READY", "result": READY, "resultUrl": f"http://hare.test/runs/{run['id']}"}
    assert client.get(f"/api/runs/{run['id']}/mail").text == MAIL.decode()


def test_the_inbox_takes_text_mails_only_and_needs_the_token_and_the_note(hare):
    client, *_ = hare
    assert deliver(client, [("policy.pdf", b"%PDF-1.4 x")]).status_code == 400
    assert deliver(client, [("q.txt", MAIL)], token="wrong").status_code == 401
    assert deliver(client, [("q.txt", MAIL)], the_note={"from": "x"}).status_code == 400
    assert client.get("/api/runs").json()["runs"] == []


def test_the_employee_edits_the_reply_then_sends_it(hare):
    client, state, horizon, _ = hare
    deliver(client, [("q.txt", MAIL)])
    state.worker.run_once(wait=True)
    run_id = only_run(client)["id"]
    edited = "Dear Mette,\n\nYes, you are covered (§4.2).\n\nAnna"
    r = client.post(f"/api/runs/{run_id}/corrections",
                    json={"by": "Anna", "changes": [{"field": "reply", "value": edited}]}).json()
    assert r["corrected"]["values"]["reply"] == edited and r["corrected"]["read_values"]["reply"] == REPLY
    assert r["corrections"][0]["corrected_by"] == "Anna"
    sent = client.post(f"/api/runs/{run_id}/store", json={"by": "Anna"}).json()
    state.worker.run_once(wait=True)
    assert sent["status"] == "STORED" and sent["status_label"] == "Sent" and sent["stored_by"] == "Anna"
    assert horizon.updates(run_id)[-1] == {"status": "DONE", "completedBy": "Anna"}
    assert client.get("/api/accuracy").json() == {
        "stored_runs": 1, "corrected_runs": 1, "fields": [{"field": "reply", "corrected_runs": 1, "right_pct": 0.0}]}


def test_correcting_the_verdict_is_checked_again(hare):
    client, state, horizon, _ = hare
    deliver(client, [("q.txt", MAIL)])
    state.worker.run_once(wait=True)
    run_id = only_run(client)["id"]
    r = client.post(f"/api/runs/{run_id}/corrections",
                    json={"by": "Anna", "changes": [{"field": "clauses", "value": "§9.9 Gadgets"}]}).json()
    assert r["corrected"]["problems"] == ["check: §9.9 Gadgets is not a clause of policy H-204518"]
    assert r["card_line"].endswith("Check the draft reply before sending.")
    state.worker.run_once(wait=True)
    assert horizon.updates(run_id)[-1]["result"] == r["card_line"]
    bad = client.post(f"/api/runs/{run_id}/corrections", json={"by": "Anna", "changes": [{"field": "covered", "value": "maybe"}]})
    assert bad.status_code == 400 and "choose one of" in bad.json()["detail"]
    assert client.post(f"/api/runs/{run_id}/corrections", json={"changes": [{"field": "reply", "value": "x"}]}).status_code == 400


def test_read_again_keeps_the_earlier_read(tmp_path):
    pipeline = FakePipeline(answer(covered="unclear", clauses=[], issues=["Could not tell"]), answer())
    api = create_service(settings(tmp_path), read=pipeline, send=FakeHorizon(), start_worker=False)
    with TestClient(api) as client:
        deliver(client, [("q.txt", MAIL)])
        api.state.worker.run_once(wait=True)
        run_id = only_run(client)["id"]
        assert only_run(client)["card_line"] == "Mette Larsen: unclear. Could not tell. Check the draft reply before sending."
        client.post(f"/api/runs/{run_id}/read-again")
        api.state.worker.run_once(wait=True)
        run = only_run(client)
        assert run["reads"] == 2 and run["card_line"] == READY


def test_a_failed_read_and_a_pipeline_that_is_down(tmp_path):
    pipeline = FakePipeline(PipelineDown("down"), ReadFailed("the pipeline refused the mail (The mail is empty)"))
    api = create_service(settings(tmp_path), read=pipeline, send=FakeHorizon(), start_worker=False)
    with TestClient(api) as client:
        deliver(client, [("q.txt", MAIL)])
        api.state.worker.run_once(wait=True)
        assert only_run(client)["status"] == "STAGED"  # the pipeline was down: it waits
        api.state.worker.run_once(wait=True)
        run = only_run(client)
        assert run["status"] == "READY" and run["error"].startswith("the pipeline refused the mail")
        assert run["card_line"].startswith("Could not answer the question:")


def test_result_line():
    assert result_line(answer()) == (READY, None)
    line, error = result_line(answer(issues=["Conditions apply: check them with the customer"], covered="partly"))
    assert line == ("Mette Larsen: partly covered (§4.2 Water damage). Conditions apply: check them with the customer. "
                    "Check the draft reply before sending.") and error is None
    assert result_line(answer(status="failed", problems=["parse: ValueError: The mail is empty"]))[1] == (
        "parse: ValueError: The mail is empty")
    quota = ("answer: ClientError: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your "
             "current quota'}}")
    line, error = result_line(answer(status="partial", problems=[quota], covered=None, clauses=[], reply=None))
    assert error == "answer: ClientError: 429 RESOURCE_EXHAUSTED."
    assert line == "Could not answer the question: answer: ClientError: 429 RESOURCE_EXHAUSTED. Needs a manual check."


def test_demo_controls(hare):
    client, state, _, _ = hare
    deliver(client, [("q.txt", MAIL)])
    headers = {"x-demo-token": "demo"}
    assert client.post("/demo/pause", headers=headers).json()["paused"] is True
    state.worker.run_once(wait=True)
    assert only_run(client)["status"] == "STAGED"  # paused: nothing is answered
    assert client.post("/demo/reset", headers=headers).json()["open"] == 0
    assert client.get("/demo/status", headers={"x-demo-token": "no"}).status_code == 403
