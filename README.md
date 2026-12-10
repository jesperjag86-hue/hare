# HARE: answers customers' coverage questions

A customer mails "Am I covered if…?". HARE finds the customer's policy by the sender's address, decides whether it is covered (yes, partly, no or unclear), cites the clauses it rests on, and drafts a reply in the customer's language. An employee checks the answer, edits the reply and presses **Send the reply**. HARE never answers a customer by itself.

Inside Horizon (the AI task board) the mail handler hands every question mail to HARE, and each one gets a card on the board that moves from Staging to Ready; the card links to its page here. Standalone, the page lets you try questions by hand.

The project has the same layout as the hiro and hippo projects next to it.

## Layout

Like Horizon's: one folder per part, and only what you edit most in the root.

```
README.md  Makefile  CLAUDE.md
hyperparams.py      every setting of the pipeline (models, prompts, rules): edit here
backend/            the Python: main.py (the graph), pipeline/, dummy_data/, tests/,
                      service/ (the API and background loop), integrations/ (Horizon, the pipeline API),
                      questions/ (corrections, storing), database/ (tables, revisions, the documents, the run_results view, the queries),
                    pyproject.toml, Dockerfile (built from the root: docker build -f backend/Dockerfile .)
frontend/           the web page
deploy/docker/      compose.yaml, and .env with the keys (copy .env.example)
docs/              the plan
```

`make` runs everything from the right folder; Python runs in `backend/` with the root on its path,
so `import hyperparams` finds `hyperparams.py`. Data, runs and the cache are in `backend/.data`,
`backend/.run` and `backend/.cache`.

## Quick start

```bash
cp deploy/docker/.env.example deploy/docker/.env              # set GEMINI_API_KEY (free key from aistudio.google.com/apikey)
make up                           # web page, pipeline API, run service and database -> http://localhost:8082
```

Without Docker:

```bash
make install
make samples       # 9 sample question mails with answer files in .data/
make run             # answer them all; prints the accuracy against the answer files
make dev-api                      # the pipeline API on :8030
make dev-web                      # the web page on :5182
make test                         # Python and web page tests (no API calls)
```

`make` lists every command.

## How a question is answered

The pipeline (`main.py`, steps in `pipeline/nodes/`, settings in `hyperparams.py`):

| Step | What it does | LLM |
|---|---|---|
| `parse` | the mail (From, Subject, a blank line, the customer's words) -> sender, address, subject, question | no |
| `policy` | the customer's policy, looked up by the sender's address in the register (`PolicyParams.register`; `demo` is `dummy_data/register.py`) | no |
| `answer` | covered (yes, partly, no, unclear), the clauses, the deductible, a draft reply, and what an employee must check | Gemini by default; `anthropic` (Claude) or `rules` (no AI) |
| `check` | every clause cited is a clause of the customer's policy; a "yes" or "partly" cites at least one; there is a reply | no |

Every step's result is cached by its settings and its input (`.cache/`), so changing a prompt only runs the answer step again. A CLI run writes each step's output per mail to `.run/<time>/`, with `summary.md` and the accuracy against the answer files (`<name>.json` next to each mail).

`provider = "rules"` in `AnswerParams` answers without AI: the clause whose topic matches words in the question. The tests use it, and it is the way to run a demo without an API key.

## The pieces

| Part | Where | Docker service |
|---|---|---|
| Pipeline API: `POST /questions` (the mail as `text/plain`), stateless and read-only | `pipeline/server.py` | `hare-pipeline` |
| Run service: the mail handler's `POST /inbox`, the runs, Horizon's cards, the web page's API | `backend/service/` (with `integrations/`, `questions/`, `database/`); also serves the web page (`service/web.py`) | `hare-runs` |
| Database: every question mail, run, answer and correction (PostgreSQL; SQLite locally) | `database/` (revisions: `database/alembic/`; the question mails: the volume `hare-documents`) | `hare-db`, before the service `hare-migrate` |
| Web page: try a question (`/`), the questions (`/runs`), one question (`/runs/<id>`) | `frontend/` | served by `hare-runs` |

On a question's page the employee sees the customer's mail, the verdict, the clauses and the policy's other clauses, and the reply in an editor. **Save the draft** keeps an edit; **Send the reply** saves the edit and marks the reply as sent, and Horizon moves the card to Completed. **Correct the answer** changes the verdict, the clauses or the deductible, and the answer is checked again. Every edit is kept with who made it; `/runs` shows per field how often employees changed what HARE wrote.

Sending stores the reply as sent; the mail itself is sent from Outlook until HARE sends through Microsoft Graph (see `PLAN.md`).

**Changing the tables: Alembic.** Every change is a revision in `backend/database/alembic/versions/` (`0001_baseline`: the tables as they were in December 2026; `0002`: documents outside the database). `python -m database upgrade` brings a database to the latest revision and rebuilds the `run_results` view; in Docker the one-shot `hare-migrate` runs it before the service, which then refuses an older database (`MIGRATE_ON_START=false`); locally and in the tests the service upgrades on start. **The documents are not in the database** when `DOCUMENTS_URL` is set (Docker: the volume `hare-documents`; Azure: Blob Storage); `DOCUMENT_RETENTION_DAYS` removes a stored run's document that many days after it was stored, keeping the run and its reads (0: kept).

## Inside Horizon

Horizon builds and starts the four containers from this folder (`HARE_PROJECT_DIR`, default `../hare` next to horizon), with the same names as in `compose.yaml`. The page is at http://localhost:8005. The mail handler hands questions to `http://hare-runs:8005/inbox` with `INBOX_TOKEN`; the run service reports to Horizon with HARE's API key. The pipeline's keys come from this project's `.env`.

**Inside Horizon, the tables are in Horizon's one database**: database `horizon`, schema `hare`, with the login `hare` (password `HARE_DB_PASSWORD` in this project's `deploy/docker/.env`), which owns only that schema and starts there. Look them up with `make hare-db` in horizon, or `make db` there for every app's schema; Horizon's README, "The database", has the picture. Run on its own (`make up` here), the app keeps its own small database.

## What is still open

See `PLAN.md`: looking policies up in HIPPO instead of the demo register (HIPPO does not yet keep the customer's address or the clause texts), sending the reply through Microsoft Graph, and handing questions that are really claims or change requests to HAVEN or HERMES.
