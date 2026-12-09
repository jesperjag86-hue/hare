# Build plan: HARE as its own project

You are moving HARE, the app that answers customers' coverage questions, out of Horizon into its own project, built the same way as HIRO and HIPPO. Read this whole plan before writing code, then build it milestone by milestone. Run the tests after every milestone.

## Status (9 Dec 2026)

Done: HARE is its own project with the hiro and hippo layout, Horizon builds it from `HARE_PROJECT_DIR`, and `horizon/ai-applications/hare` is removed. Milestones 1, 2, 3, 5, 6, 7 and 8 are done (the answer step reads with Gemini by default; `provider="rules"` is the old no-AI reader). Still open: milestone 4 (look policies up in HIPPO instead of `dummy_data/register.py`; see open question 1) and sending the reply through Microsoft Graph.

## 1. Goal

HARE works today, but it lives inside Horizon (`horizon/ai-applications/hare`) and is built on Horizon's shared app code (`horizon/ai-applications/shared/aiapp_core`). It answers from a demo policy register (`hare/policies.py`), not from real policies.

Making HARE a separate project, like `hiro` and `hippo`, gives it:

1. Its own pipeline with `hyperparams.py`, so the reading can be tuned and measured like HIRO's.
2. Its own database and page, and its own deploys.
3. **Real policies:** HARE looks the customer's policy up in HIPPO (what HIPPO read and stored) instead of the demo register.
4. Horizon only builds and starts it (`HARE_PROJECT_DIR`, default `../hare`), as it does for HIRO and HIPPO.

What HARE does stays the same: a customer asks "Am I covered if…?", HARE finds the policy, drafts a reply that cites the clauses, and an employee edits and sends it. **HARE never answers a customer by itself.**

**Done** means: `make up` in Horizon builds HARE from this project, the demo questions go from the mail router to Ready cards, the drafts cite clauses from policies stored in HIPPO, and `horizon/ai-applications/hare` is removed.

## 2. Hard constraints

1. Python 3.11+, `uv`, FastAPI, PostgreSQL (SQLite for tests), the same stack as HIRO and HIPPO. No dependency on Horizon's `aiapp_core`: copy what is needed.
2. All tuning in `hyperparams.py`, one frozen class per step, values as defaults. Follow `hiro/CLAUDE.md`: no module level globals, `main.py` and `hyperparams.py` minimal, `pipeline/` stateless.
3. Type hints everywhere; `mypy` strict and `ruff check` pass.
4. **Single exit point per function.**
5. **No dashes in prose** in comments, docstrings, README and logs.
6. Never log secrets or full mail bodies.
7. Docker image runs as a normal user and answers `GET /health`.
8. LLM: Claude as today (`ANTHROPIC_API_KEY`), with the provider and model in `hyperparams.py` so Mistral can be tried like in the mailhandler.
9. Never commit `.env` or real customer mail; dummy data is generated in `dummy_data/`.
10. Keep the Horizon and mail router contracts unchanged: `POST /inbox` with `INBOX_TOKEN`, a `.txt` mail plus a note, and the four Horizon calls.

## 3. Input

1. Mail router topic **`Q&A`** (exists). The router hands over the mail as `question_<name>.txt` (From, To, Date, Subject, the customer's words), no PDF.
2. `POST /inbox`, the same multipart form as today; files other than `.txt` are refused.
3. Dummy data: the current demo questions, plus questions whose senders match the policies in HIPPO's demo data, in Danish and English.

## 4. Pipeline

Move the logic of `hare/spec.py` into nodes:

1. `parse`: sender name and email, subject and question from the mail text (today `_sender`, `_header`).
2. `policy_lookup`: find the customer's policy in HIPPO (`GET /api/records` on `HIPPO_URL`, with `INBOX_TOKEN`) by sender email, then by name or a policy number in the mail. Fall back to the demo register only in demo mode. Several policies: pass all, the model picks.
3. `answer`: the LLM with structured output into `CoverageAnswer` (as today: customer, policy number, question, covered `yes` `partly` `no` `unclear`, clauses, deductible, reply, issues). Prompts move to `hyperparams.py`.
4. `check`: every cited clause must exist in the policy text; a missing clause or an empty `clauses` list with `covered` `yes` becomes an issue.
5. Dummy reader: keep `answer_from_policy` as the no AI reader for demo mode and tests.

"Check the draft reply before sending": no policy found, issues not empty, a clause check failed, `covered` is `partly` or `unclear`.

## 5. Output and the validation page

As today: the question, the policy and the cited clauses (shown in full), the covered verdict, the deductible, the issues, the draft reply in a text box, and **Send the reply** (stores it), **Read again**, **Reject**. Store keeps the edited reply; sending through Microsoft Graph is a later milestone.

## 6. Horizon integration

Unchanged: `STAGED` taking over the mail's card, `RUNNING`, `READY` with the summary ("Mette Larsen: partly covered (§4.2 Water damage). Draft reply ready to check and send."), `DONE` with `completedBy` when the reply is stored.

Horizon changes:
1. `deploy/docker/docker-compose.yml`: build `hare` from `${HARE_PROJECT_DIR:-../../../hare}` with its own `.env`, port 8005 kept, plus a `hare-db` service.
2. Remove `ai-applications/hare` and HARE from `make test-python`; update both READMEs.
3. Mailhandler: nothing changes (`HARE_INBOX` stays).

## 7. Project layout

Mirror `hiro` and `hippo`:

```
hare/
    CLAUDE.md  README.md  PLAN.md  pyproject.toml  uv.lock  .env.example
    hyperparams.py  main.py  Makefile  compose.yaml  Dockerfile
    pipeline/        nodes: parse, policy_lookup, answer, check
    runs/            run service: /inbox, store, Horizon client, HIPPO client, settings
    frontend/        the validation page
    dummy_data/      question mails and the demo policy register
    tests/
```

## 8. Milestones

1. Skeleton: project, `hyperparams.py`, `/health`, Dockerfile, tests run.
2. Copy `CoverageAnswer`, the prompts and the dummy reader; port `tests/test_hare.py`.
3. Pipeline nodes `parse`, `answer`, `check` with a fake LLM in tests.
4. `policy_lookup` against HIPPO, with a fake HIPPO in tests.
5. Run service: `/inbox`, database, Horizon calls.
6. Frontend validation page.
7. Horizon compose switch to this project; full demo run; remove the old folder.
8. Accuracy report on the dummy questions (`main.py --evaluate`): verdict and cited clauses against expected answers.

## 9. Metrics

1. Time from question received to reply sent.
2. Share of drafts sent without edits.
3. Share of questions with the policy found automatically.
4. Wrong verdicts found at validation (target: no `yes` on an uncovered case).

## 10. Open questions

1. Does HIPPO store the clause text HARE needs to cite, or only the UW lines? If only lines, HARE needs the policy PDF too.
2. Should HARE keep Claude, or move to Mistral like the mailhandler?
3. Questions that are really claims or change requests: hand them to HAVEN or HERMES?
