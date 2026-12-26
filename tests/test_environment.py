def test_runs_postgres_18(db):
    assert db.info.server_version // 10000 == 18


def test_required_extensions_are_installed(db):
    installed = {name for (name,) in db.execute("SELECT extname FROM pg_extension")}
    assert {"pg_textsearch", "pg_trgm", "unaccent", "ltree"} <= installed


def test_bm25_ranks_spanish_text(db):
    db.execute("CREATE TABLE smoke (id int, body text)")
    db.execute(
        "INSERT INTO smoke VALUES (1, 'Los envíos tardan tres días'),"
        " (2, 'Las devoluciones se aceptan durante treinta días'), (3, 'Horario de la tienda')"
    )
    db.execute("CREATE INDEX smoke_bm25 ON smoke USING bm25 (body) WITH (text_config = 'spanish')")
    first = db.execute(
        "SELECT id FROM smoke ORDER BY body <@> to_bm25query('devolución', 'smoke_bm25') LIMIT 1"
    ).fetchone()
    assert first == (2,)
