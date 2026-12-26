def test_runs_postgres_18(db):
    assert db.info.server_version // 10000 == 18


def test_required_extensions_are_installed(db):
    installed = {name for (name,) in db.execute("SELECT extname FROM pg_extension")}
    assert {"pg_textsearch", "pg_trgm", "unaccent", "fuzzystrmatch", "ltree"} <= installed
