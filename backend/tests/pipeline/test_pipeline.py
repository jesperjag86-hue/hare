import json
from dataclasses import replace

import pytest

import hyperparams
from dummy_data.questions import question_specs
from pipeline.nodes.check import check_answer, clause_number
from pipeline.nodes.parse import parse_mail
from tests.conftest import get_config, run_one, run_pipeline


def mail(sender: str, subject: str, body: str = "") -> bytes:
    return f"From: {sender}\nTo: questions@company.test\nSubject: {subject}\n\n{body}\n".encode()


def test_parse_reads_sender_subject_and_body_and_decodes_mime_headers():
    out = parse_mail(mail("Lars Poulsen <Lars.Poulsen@kunde.test>", "Er jeg =?utf-8?q?d=C3=A6kket=3F?=", "Hej"),
                     hyperparams.ParseParams()).result
    assert (out["sender"], out["email"], out["subject"], out["body"]) == (
        "Lars Poulsen", "lars.poulsen@kunde.test", "Er jeg dækket?", "Hej")
    assert out["mail"].startswith("From: Lars Poulsen <Lars.Poulsen@kunde.test>\nSubject: Er jeg dækket?")


def test_parse_takes_a_mail_without_headers_as_the_body():
    out = parse_mail(b"Am I covered if my bike is stolen?", hyperparams.ParseParams()).result
    assert out["email"] is None and out["body"] == "Am I covered if my bike is stolen?"


def test_parse_refuses_an_empty_mail():
    with pytest.raises(ValueError):
        parse_mail(b"  \n ", hyperparams.ParseParams())


def test_rules_answer_every_sample_question_right(workdir):
    record = run_pipeline(get_config("rules"), evaluate=True, data_dir=workdir["data"],
                          run_root=workdir["runs"], cache_root=workdir["cache"])
    assert record["summary"]["mails"] == len(question_specs()) and record["summary"]["failed"] == 0
    assert record["score"]["all_keys_correct"] == len(question_specs())
    assert record["summary"]["llm_calls"] == 0


def test_the_answer_cites_the_customers_clause_and_the_check_agrees(workdir):
    payload = run_one(workdir["data"] / "mette_larsen" / "washing_machine.txt", get_config("rules"), workdir["root"])
    v = payload["values"]
    assert (v["customer"], v["policy_number"], v["covered"]) == ("Mette Larsen", "H-204518", "yes")
    assert "§4.2 Water damage" in v["clauses"] and v["reply"].startswith("Dear Mette Larsen")
    assert "DKK 2,500.00" in v["reply"] and v["deductible"] == 2500.0
    assert v["complete"] is True and payload["status"] == "ok"


def test_unknown_sender_needs_a_person(workdir):
    payload = run_one(workdir["data"] / "unknown" / "storm_stranger.txt", get_config("rules"), workdir["root"])
    v = payload["values"]
    assert v["covered"] == "unclear" and v["policy_number"] is None and v["complete"] is False
    assert any("no policy was found" in w for w in payload["warnings"])


def test_gemini_gets_the_mail_and_the_policy(workdir, mock_gemini):
    payload = run_one(workdir["data"] / "sofie_nielsen" / "dropped_laptop.txt", get_config(), workdir["root"])
    assert payload["values"]["covered"] == "yes" and payload["status"] == "ok"
    (call,) = mock_gemini.calls
    assert call["model"] == hyperparams.AnswerParams().model
    assert "<mail>" in call["contents"] and "I dropped my laptop" in call["contents"]
    assert "Policy HH-88124" in call["contents"] and "§5.1 Accidental damage" in call["contents"]
    schema = call["config"].response_json_schema["properties"]
    assert {"covered", "clauses", "reply", "issues"} <= set(schema)


def test_a_clause_the_policy_does_not_have_is_flagged(workdir, mock_gemini):
    mock_gemini.reply_override = {"question": "Laptop", "covered": "yes", "clauses": ["§9.9 Gadgets"],
                                  "deductible": None, "reply": "Dear Sofie, yes.", "issues": []}
    payload = run_one(workdir["data"] / "sofie_nielsen" / "dropped_laptop.txt", get_config(), workdir["root"])
    assert payload["values"]["complete"] is False
    assert payload["warnings"] == ["check: §9.9 Gadgets is not a clause of policy HH-88124"]


def test_check_rules():
    params = hyperparams.CheckParams()
    base = {"policy_number": "H-1", "policy_clauses": ["§4.2 Water damage"], "covered": "yes",
            "clauses": ["§4.2 Water damage"], "reply": "Dear X"}
    assert check_answer(base, params).result == {"complete": True, "warnings": []}
    assert check_answer({**base, "clauses": []}, params).result["warnings"] == [
        "check: the answer says 'yes' but cites no clause"]
    assert check_answer({**base, "covered": "no", "clauses": []}, params).result["complete"] is True
    assert check_answer({**base, "reply": " "}, params).result["warnings"] == ["check: the draft reply is empty"]
    assert clause_number("§ 4.2 Water") == "§4.2" and clause_number("Water damage") is None


def test_cache_makes_a_second_run_free(workdir):
    cfg = get_config("rules")
    kwargs = dict(data_dir=workdir["data"], run_root=workdir["runs"], cache_root=workdir["cache"])
    run_pipeline(cfg, **kwargs)
    second = run_pipeline(cfg, **kwargs)
    assert second["summary"]["cache_misses"] == 0


def test_changing_a_prompt_runs_only_the_answer_again(workdir, mock_gemini):
    cfg = get_config()
    kwargs = dict(data_dir=workdir["data"], run_root=workdir["runs"], cache_root=workdir["cache"])
    run_pipeline(cfg, **kwargs)
    changed = replace(cfg, answer=replace(cfg.answer, system_prompt=cfg.answer.system_prompt + "\nBe brief."))
    second = run_pipeline(changed, **kwargs)
    caches = {n: c for r in second["results"] for n, c in r["cache"].items()}
    assert caches["parse"] == "hit" and caches["policy"] == "hit" and caches["answer"] == "miss"


def test_every_hyperparameter_is_read(workdir, mock_gemini):
    record = run_pipeline(get_config(), data_dir=workdir["data"], run_root=workdir["runs"], cache_root=workdir["cache"])
    assert record["params_check"] == {"unused": {}, "not_run": []}


def test_the_run_folder_has_each_steps_output(workdir):
    record = run_pipeline(get_config("rules"), data_dir=workdir["data"], run_root=workdir["runs"],
                          cache_root=workdir["cache"])
    folder = workdir["runs"] / record["run_dir"].split("/")[-1] / "ida_krogh" / "bike_stolen"
    assert sorted(p.name for p in folder.iterdir()) == [
        "1_parse.json", "2_policy.json", "3_answer.json", "4_check.json", "handoff.json", "nodes.json"]
    assert json.loads((folder / "3_answer.json").read_text())["covered"] == "partly"
