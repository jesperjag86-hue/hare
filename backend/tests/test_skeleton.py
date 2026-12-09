from dummy_data.questions import question_specs
from dummy_data.register import demo_register


def test_sample_data_layout(sample_data):
    mails = {p.relative_to(sample_data).as_posix() for p in sample_data.glob("*/*.txt")}
    assert mails == {f"{s.folder}/{s.filename}" for s in question_specs()}
    for mail in mails:  # every question has its answer file next to it
        assert (sample_data / mail).with_suffix(".json").is_file(), mail


def test_customer_data_and_secrets_are_not_tracked_by_git(repo_root):
    ignore = (repo_root / ".gitignore").read_text().splitlines()
    assert {".data/", ".env", ".run/", ".cache/", ".runs-data/"} <= set(ignore)


def test_every_sample_customer_but_one_has_a_policy():
    emails = {p.email for p in demo_register()}
    senders = [s.sender.split("<")[1].rstrip(">") for s in question_specs()]
    assert [e for e in senders if e not in emails] == ["karl@kunde.test"]  # the stranger: needs a person


def test_the_demo_mails_customers_are_in_the_register():
    """Horizon's demo mails (the mailhandler project) ask as these four customers."""
    emails = {p.email for p in demo_register()}
    assert {"mette.larsen@kunde.test", "lars.poulsen@kunde.test", "sofie.nielsen@kunde.test",
            "jonas.berg@kunde.test"} <= emails
