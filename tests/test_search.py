import pytest

from docuparse.clients import client_role, provision
from docuparse.ingest import SectionInput, put_document
from tests.conftest import TEST_DATABASE

FIND = """
    SELECT document.slug, section.path
    FROM docuparse.search_sections(%s, 10, %s, %s) AS hit
    JOIN docuparse.section ON section.id = hit.section_id
    JOIN docuparse.document ON document.id = section.document_id
    ORDER BY hit.score DESC, hit.section_id
"""


def find(connection, *queries, documents=None, collections=None):
    return connection.execute(FIND, (list(queries), documents, collections)).fetchall()


@pytest.mark.parametrize(
    "accented, plain",
    [
        ("devolución", "devolucion"),
        ("póliza adicional", "poliza adicional"),
        ("garantía de fabricación", "garantia de fabricacion"),
        ("estantería", "estanteria"),
        ("artículos dañados", "articulos danados"),
    ],
)
def test_accents_do_not_change_results(agent, accented, plain):
    connection = agent("casa-nogal")
    found = find(connection, accented)
    assert found and found == find(connection, plain)


@pytest.mark.parametrize("query", ["administración", "administracion", "administraciones"])
def test_administracion_is_found_with_or_without_accent_and_in_plural(db, clients, query):
    sections = [SectionInput("Trámites", "Las administraciones públicas responden en un mes.")]
    put_document(db, clients["casa-nogal"], "general", "tramites", "Guía", sections)
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    assert find(db, query)[0] == ("tramites", "Trámites")


@pytest.mark.parametrize(
    "singular, plural",
    [("administración", "administraciones"), ("devolucion", "devoluciones"), ("revisión", "revisiones"),
     ("garantía", "garantias"), ("camion", "camiones")],
)
def test_singular_and_plural_share_a_stem(db, singular, plural):
    assert db.execute("SELECT docuparse.stems(%s) = docuparse.stems(%s)", (singular, plural)).fetchone()[0]


def test_natural_question_matches_without_all_its_words(agent):
    found = find(agent("casa-nogal"), "¿Qué pasa si no hay nadie en casa cuando llega el pedido?")
    assert ("envios-y-entregas", "Entrega fallida") in found


@pytest.mark.parametrize(
    "typo, expected",
    [
        ("MES-018", "Mesa Roble Alto"),
        ("lisuadora", "Licuadora Brisa 600"),
        ("estantreia", "Estantería Delta"),
        ("escritorio conpacto", "Escritorio Compacto"),
    ],
)
def test_typos_still_find_the_section(agent, typo, expected):
    assert expected in [path for _, path in find(agent("casa-nogal"), typo)]


def test_a_typo_in_the_key_word_is_not_buried_by_common_words(db, clients):
    sections = [SectionInput(f"Derecho {n}", "Derecho a la consulta. " * 3) for n in range(20)]
    sections.append(SectionInput("Portabilidad", "Derecho a la portabilidad de los datos."))
    put_document(db, clients["casa-nogal"], "general", "ley", "Ley", sections)
    db.execute("SELECT docuparse.refresh_terms(%s)", (clients["casa-nogal"],))
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    assert ("ley", "Portabilidad") in find(db, "derecho a la portavilidad")[:3]


@pytest.mark.parametrize(
    "part, expected",
    [("0600", ["Licuadora Brisa 600"]), ("LIC0600", ["Licuadora Brisa 600"]), ("lic-06", ["Licuadora Brisa 600"]),
     ("-0180", ["Mesa Roble Alto"]), ("999", [])],
)
def test_part_of_a_code_finds_its_product(agent, part, expected):
    assert [path for _, path in find(agent("casa-nogal"), part)][:1] == expected


def test_an_exact_code_in_a_long_list_beats_common_words(db, clients):
    listed = "; ".join(f"0{n} artículo{n}" for n in range(600, 900))
    sections = [SectionInput("Lista", listed)]
    sections += [SectionInput(f"Código {n}", f"Código civil, código penal {n}.") for n in range(12)]
    put_document(db, clients["casa-nogal"], "general", "x", "X", sections)
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    assert find(db, "código 0604")[0] == ("x", "Lista")


def test_a_code_mixing_parts_of_others_is_not_taken_as_known(agent):
    connection = agent("casa-nogal")
    query = "SELECT word, suggestion FROM docuparse.corrections(%s)"
    assert connection.execute(query, ("MES-0180",)).fetchall() == []
    assert connection.execute(query, ("SES-0180",)).fetchall() == [("ses-0180", "mes-0180")]
    assert connection.execute(query, ("LIC-0180",)).fetchall() != []


def test_known_words_are_never_corrected(agent):
    connection = agent("casa-nogal")
    assert connection.execute(
        "SELECT * FROM docuparse.corrections('garantías del sofá LIC-0600')"
    ).fetchall() == []


def test_corrections_use_only_the_clients_vocabulary(agent):
    query = "SELECT suggestion FROM docuparse.corrections('lisuadora')"
    assert agent("casa-nogal").execute(query).fetchall() == [("licuadora",)]
    assert agent("academia-faro").execute(query).fetchall() == []


def test_unrelated_query_returns_nothing(agent):
    assert find(agent("casa-nogal"), "xyzzy qwerty") == []


def test_several_queries_are_fused(agent):
    connection = agent("casa-nogal")
    found = find(connection, "caducidad de los puntos", "licuadora")
    assert {("programa-puntos", "Caducidad"), ("catalogo-cocina", "Licuadora Brisa 600")} <= set(found[:4])


def test_filters_limit_the_documents(agent):
    connection = agent("casa-nogal")
    found = find(connection, "vigencia del contrato", documents=["contrato-textiles-rivera"])
    assert found and {slug for slug, _ in found} == {"contrato-textiles-rivera"}
    assert find(connection, "contrato", collections=["no-existe"]) == []


def test_query_text_is_not_executed(agent):
    connection = agent("casa-nogal")
    assert find(connection, "'); DROP TABLE docuparse.section; --", "%s %L $1 garantía")
    assert find(connection, "garantía")


def test_bm25_index_is_usable_through_row_security(agent):
    connection = agent("casa-nogal")
    connection.execute("SET LOCAL enable_sort = off")  # Small tables are otherwise read in full
    plan = connection.execute(
        "EXPLAIN SELECT id FROM docuparse.section"
        " ORDER BY section <@> bm25_query('docuparse.section_bm25', bm25_field('search_text', 'garantia'))"
        " LIMIT 5"
    ).fetchall()
    assert any("Index Scan using section_c" in line for (line,) in plan)


@pytest.fixture
def small_client(db):
    """Search a client that only has the given sections."""

    def load(*bodies: str):
        client = db.execute("SELECT docuparse.create_client('pequeño')").fetchone()[0]
        provision(db, client)
        put_document(db, client, "general", "ley", "Ley", [SectionInput(f"S{n}", body) for n, body in enumerate(bodies)])
        db.execute("SELECT docuparse.refresh_terms(%s)", (client,))
        db.execute(f"SET LOCAL ROLE {client_role(client, TEST_DATABASE)}")
        return db

    return load


@pytest.mark.parametrize(
    "asked, written",
    [
        ("quiero devolverlos", "Plazo para la devolución del producto."),
        ("si me despiden", "El despido se comunica por escrito."),
        ("¿me tienen que notificar?", "La notificación se hace por correo."),
        ("cuándo se protegen", "Normas de protección."),
        ("quiero comprar", "Al adquirir un bien se entrega la factura."),
    ],
)
def test_forms_nouns_and_synonyms_of_a_word_find_its_section(small_client, asked, written):
    assert find(small_client("Horario de atención.", written), asked)[:1] == [("ley", "S1")]


def test_the_same_word_beats_its_family_and_its_family_beats_synonyms(small_client):
    connection = small_client("El cliente puede adquirir.", "El cliente puede vender.", "El cliente puede ver la venta.")
    assert [path for _, path in find(connection, "vender")] == ["S1", "S2"]


def test_several_queries_are_searched_as_written(small_client):
    connection = small_client("Al adquirir un bien se entrega la factura.", "Horario de atención.")
    assert find(connection, "comprar") == find(connection, "comprar", "comprar") == [("ley", "S0")]
    assert find(connection, "comprar", "horario") == [("ley", "S1")]


def test_related_words_are_only_those_of_the_client(small_client):
    connection = small_client("Plazo para la devolución.")
    assert connection.execute("SELECT * FROM docuparse.related_words('devolver')").fetchone() == ("devolución", None)
    assert connection.execute("SELECT * FROM docuparse.related_words('LIC-0600 123')").fetchone() == (None, None)


def test_stop_words_do_not_count_without_their_accent(db, small_client):
    stop_words = "¿Cuánto más? Sí, también están los míos; habría, tendrían"
    assert db.execute("SELECT docuparse.stems(%s)", (stop_words,)).fetchone() == ([],)
    assert db.execute("SELECT docuparse.stems('tenia SI-20')").fetchone()[0] == ["-20", "si", "teni"]
    connection = small_client("Si es más, sí.", "Multa por retraso.")
    assert find(connection, "¿Cuánto más es la multa si están?") == [("ley", "S1")]
