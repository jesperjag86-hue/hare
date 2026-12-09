"""The run service: HARE inside Horizon.

The pipeline (``pipeline/``) answers one question mail and stores nothing. This service
keeps the *runs*: every question mail it receives, the pipeline's answer and draft
reply, and whether an employee sent the reply. It

- takes question mails from Horizon's mail handler (POST /inbox), as plain text,
- answers each one with the pipeline API (POST /questions), with this project's own
  settings (hyperparams.py),
- keeps the run in its own database (``RunStore``: PostgreSQL, or SQLite locally),
- reports each run to Horizon's board, with a link to its page: /runs/<id>,
- serves the runs to the web page (/api/runs/...), where an employee edits the reply,
  corrects the answer and sends it, or reads the mail again.

Horizon keeps only the card: status, one line of text and the link.

    python -m runs        # settings from environment variables (runs/settings.py)
"""
