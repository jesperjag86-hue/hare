from service.settings import RunServiceSettings


def test_the_password_comes_from_the_projects_env_not_the_url():
    s = RunServiceSettings.from_env({"DATABASE_URL": "postgresql://hare@hare-db:5432/hare",
                                     "HARE_DB_PASSWORD": "s3cret/@x"})
    assert s.database_password == "s3cret/@x"
    assert s.database() == "postgresql://hare:s3cret%2F%40x@hare-db:5432/hare"  # URL-safe


def test_database_password_wins_and_a_url_with_its_own_password_is_kept():
    env = {"DATABASE_URL": "postgresql://hare:inline@db/hare", "DATABASE_PASSWORD": "a", "HARE_DB_PASSWORD": "b"}
    s = RunServiceSettings.from_env(env)
    assert s.database_password == "a" and s.database() == "postgresql://hare:inline@db/hare"


def test_sqlite_and_no_password_are_unchanged():
    assert RunServiceSettings().database() == "sqlite:///.runs-data/runs.db"
    url = "postgresql://hare@db/hare"
    assert RunServiceSettings.from_env({"DATABASE_URL": url}).database() == url
