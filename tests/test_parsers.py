import json

import pytest

from docuparse import tools
from docuparse.clients import client_role
from docuparse.ingest import put_document
from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.pdf import _clean, read_pdf
from docuparse.parsers.structure import Line, join_lines, split_sections
from tests.conftest import TEST_DATABASE
from tests.pdf_files import make_pdf

LAW = """\
LEY DE EJEMPLO
Que, el artículo 1 de la Constitución dispone lo siguiente:
Título I
Capítulo I
ÁMBITO DE
Art. 1.- Objeto.- Esta ley regula el
ejemplo.
Art. 2.- Derecho a no ser objeto de una decisión basada única o
parcialmente en máquinas.- Toda persona tiene derecho.
Capítulo II de esta ley se aplica también.
Ar. 3.- Errata.- El original escribe mal la abreviatura.
Sección I
REGLAS
Artículo 4.- Sin nombre propio en este artículo
Art. 5.- Plazos.- Según las
disposiciones de las leyes
Art. 12 de otra ley, son diez días.
Art. 6.- Final.- Fin.
DISPOSICIONES REFORMATORIAS
Primera.- En otra ley, sustitúyase:
Art. 7.- Ajeno.- Texto de otra ley.
Segunda.- Otra reforma.
DISPOSICIÓN FINAL
Entra en vigor hoy.""".splitlines()


def test_law_is_split_by_its_own_articles():
    sections = split_sections([Line(1 + number // 12, text) for number, text in enumerate(LAW)])
    chapter = "Título I > Capítulo I. ÁMBITO DE"
    assert [section.path for section in sections] == [
        "Inicio",
        f"{chapter} > Art. 1. Objeto",
        f"{chapter} > Art. 2. Derecho a no ser objeto de una decisión basada única o parcialmente en máquinas",
        f"{chapter} > Art. 3. Errata",
        f"{chapter} > Sección I. REGLAS > Art. 4",
        f"{chapter} > Sección I. REGLAS > Art. 5. Plazos",
        f"{chapter} > Sección I. REGLAS > Art. 6. Final",
        "DISPOSICIONES REFORMATORIAS > Primera",
        "DISPOSICIONES REFORMATORIAS > Segunda",
        "DISPOSICIÓN FINAL",
    ]
    assert sections[1].body == "Art. 1.- Objeto.- Esta ley regula el ejemplo."
    assert "Capítulo II de esta ley se aplica también." in sections[2].body
    assert "Art. 12 de otra ley" in sections[5].body
    assert "Art. 7.- Ajeno" in sections[7].body


def test_headings_in_lower_case_and_annexes_are_recognized():
    text = """\
Capítulo I
Disposiciones generales
Art. 1.- Objeto.- Uno.
Capítulo II Derechos de las personas
Art. 2.- Acceso.- Dos.
Art. 3.- Olvido.- Tres.
Art. 4.- Quejas.- Tres.
Art. 5.- Plazos.- Tres.
Disposiciones Reformatorias
Primera.- Cámbiese:
Art. 1.- Ajeno.- Otra ley.
Título II
Anexo de tarifas
Art. 1.- Tarifas.- Cuatro.
Art. 2.- Pagos.- Cinco.""".splitlines()
    assert [s.path for s in split_sections([Line(1, line) for line in text])] == [
        "Capítulo I. Disposiciones generales > Art. 1. Objeto",
        "Capítulo II. Derechos de las personas > Art. 2. Acceso",
        "Capítulo II. Derechos de las personas > Art. 3. Olvido",
        "Capítulo II. Derechos de las personas > Art. 4. Quejas",
        "Capítulo II. Derechos de las personas > Art. 5. Plazos",
        "Disposiciones Reformatorias > Primera",
        "Título II. Anexo de tarifas > Art. 1. Tarifas",
        "Título II. Anexo de tarifas > Art. 2. Pagos",
    ]


def test_a_law_can_open_with_provisions_that_contain_articles():
    for name in ("DISPOSICIONES FUNDAMENTALES", "DISPOSICIONES GENERALES"):
        text = [name, *(f"Art. {n}.- Tema {n}.- Texto." for n in (1, 2)), "TÍTULO I", "Del contrato",
                *(f"Art. {n}.- Tema {n}.- Texto." for n in (3, 4, 5)), "DISPOSICIONES FINALES", "Primera.- Rige hoy.",
                "Art. 6.- Ajeno.- De otra ley."]
        assert [s.path for s in split_sections([Line(1, line) for line in text])] == [
            f"{name} > Art. 1. Tema 1", f"{name} > Art. 2. Tema 2",
            *(f"TÍTULO I. Del contrato > Art. {n}. Tema {n}" for n in (3, 4, 5)), "DISPOSICIONES FINALES > Primera",
        ]


def test_articles_added_by_a_reform_have_their_own_section():
    text = ["Art. 1.- Uno.- A.", "Art. 1.1.- Añadido..- (Agregado por la Ley 5).- B.", "Art. 1.2.- (Sustituido).- C.",
            "Art. 4.2.- Adelantado.- X.", "Art. 2.- Dos.-(Reformado).- D.", "Art. 1.3.- Ajeno.- E.", "Art. 3.- Tres.- F.", "Art. 4.- Cuatro.- G."]
    text += ["Art. 5.- Cinco.- H."]
    assert [s.path for s in split_sections([Line(1, line) for line in text])] == [
        "Art. 1. Uno", "Art. 1.1. Añadido", "Art. 1.2", "Art. 4.2. Adelantado", "Art. 2. Dos", "Art. 3. Tres", "Art. 4. Cuatro", "Art. 5. Cinco",
    ]


def test_articles_without_number_are_recognized():
    text = [f"Art. {n}.- Tema.- Texto." for n in range(1, 6)]
    text[3:3] = ["Art. (...).- Del teletrabajo.- (Agregado).- En casa.", "Art. ... (2).- (Agregado).- Más.", "Art. … .- Fin."]
    paths = [s.path for s in split_sections([Line(1, line) for line in text])]
    assert paths[3:6] == [
        "Art. innumerado, tras el 3. Del teletrabajo", "Art. innumerado (2), tras el 3", "Art. innumerado, tras el 3",
    ]


def test_headers_are_removed_from_two_page_documents():
    lines = [Line(n, t) for n in (1, 2) for t in ("Empresa S.A.", f"Texto propio {'ab'[n - 1]}.", f"Hoja {n}")]
    assert [s.body for s in split_sections(lines)] == ["Texto propio a.", "Texto propio b."]


def test_pages_without_text_are_listed(tmp_path):
    file = tmp_path / "mixto.pdf"
    file.write_bytes(make_pdf([[("Una página con bastante texto para que el documento entero supere el mínimo exigido.", 10)], [], []]))
    assert read_pdf(file).warnings == ["no text on pages 2, 3, blank or scanned"]


def test_short_rulings_are_split_by_their_articles_but_quotes_are_not():
    ruling = ["ACUERDO 12", "Que es necesario.", "Art. 1.- Objeto.- Regular.", "Art. 2.- Ámbito.- Todos.", "Dado en Quito."]
    assert [s.path for s in split_sections([Line(1, text) for text in ruling])] == ["Inicio", "Art. 1. Objeto", "Art. 2. Ámbito"]
    for quoted in (["Art. 7.- Uno.- Texto.", "Art. 8.- Dos.- Texto."], ["Art. 1.- Uno.- Texto.", "Art. 5.- Dos.- Texto."], ["Art. 1.- Solo.- Texto."]):
        assert [s.path for s in split_sections([Line(1, text) for text in ["Manual", *quoted]])] == ["Página 1"]
    long = [*ruling, *(f"Explicación {'larga ' * 30}{'ab'[n % 2] * (n + 1)}." for n in range(200))]
    assert not any("Art." in s.path for s in split_sections([Line(1, text) for text in long]))


def scramble(text):
    return "".join(chr(ord(c) + 3) if c.isalpha() and c.isascii() else c for c in text)


def test_pages_whose_fonts_hide_the_letters_are_reported_and_not_stored(tmp_path):
    themes = ("inventario", "presupuesto", "calendario")  # Equal lines on every page would be taken for headers
    orders = ("revisa", "firma", "archiva", "comunica", "ordena")
    pages = [[(f"El responsable de cada unidad {order} el {theme} y avisa.", 10) for order in orders] for theme in themes]
    hidden = [(scramble(text), size) for text, size in pages[0]]
    file = tmp_path / "mixto.pdf"
    file.write_bytes(make_pdf([pages[0], hidden, pages[1], pages[2]]))
    sections, warnings = read_pdf(file)
    assert "pages 2 left out" in warnings[0]
    assert "uhvsrqvdeoh" not in " ".join(s.body for s in sections).lower()
    file.write_bytes(make_pdf([hidden, hidden, pages[0]]))
    with pytest.raises(UnreadableDocument, match="needs OCR"):
        read_pdf(file)
    codes = [(" ".join(f"XKR-{n}{m}" for m in range(8)), 10) for n in range(5)]
    file.write_bytes(make_pdf([codes, pages[0]]))
    assert read_pdf(file).warnings == []


def test_every_line_of_a_law_is_kept():
    text = " ".join(f"{s.path} {s.body}" for s in split_sections([Line(1, line) for line in LAW]))
    for word in " ".join(LAW).split():
        assert word in text


def test_other_documents_are_split_by_font_size():
    lines = [Line(1, "Boletín", 30), Line(1, "Noviembre", 20)]
    lines += [Line(2, "Contenido", 18), Line(2, "1 Introducción ........ 3", 10)]
    lines += [Line(3, "1 Introducción", 14), Line(3, "Texto de la introducción que ocupa lo suyo.", 10)]
    lines += [Line(3, "1.1 Alcance de la", 12), Line(3, "operación", 12), Line(4, "Más texto.", 10)]
    lines += [Line(4, "2 Resultados", 14), Line(4, "Subió.", 10)]
    assert [(s.path, s.body, s.pages) for s in split_sections(lines)] == [
        ("1 Introducción", "Texto de la introducción que ocupa lo suyo.", (3, 3)),
        ("1 Introducción > 1.1 Alcance de la operación", "Más texto.", (4, 4)),
        ("2 Resultados", "Subió.", (4, 4)),
    ]


def test_bold_lines_as_large_as_the_text_are_headings_but_not_emphasis():
    text = "Texto normal que ocupa una línea entera y termina aquí."
    lines = [
        Line(1, "1. Tratamiento", 14, True), Line(1, text, 11),
        Line(1, "¿Cuándo se deriva a un paciente con", 11, True), Line(1, "hipertensión?", 11, True), Line(1, text, 11),
        Line(1, "Restricción de sal", 11, True), Line(1, "La sal se limita según la guía de la", 11),
        Line(1, "Organización Mundial", 11, True), Line(1, "y se revisa cada año.", 11),
        Line(1, "Importante:", 11, True), Line(1, text, 11), Line(1, "Esto es un aviso.", 11, True), Line(1, text, 11),
        Line(1, "Dosis", 9, True), Line(1, "5 mg", 9), Line(1, text, 11), Line(1, text, 11), Line(1, text, 11),
    ]  # fmt: skip
    assert [s.path for s in split_sections(lines)] == [
        "1. Tratamiento",
        "1. Tratamiento > ¿Cuándo se deriva a un paciente con hipertensión?",
        "1. Tratamiento > Restricción de sal",
    ]
    everything = [line._replace(bold=True, size=11) for line in lines]
    assert [s.path for s in split_sections(everything)] == ["Página 1"]


@pytest.mark.parametrize("count", [1, 45, 60, 61, 100, 333])
def test_very_long_sections_are_split_without_losing_or_repeating_a_line(count):
    words = ("".join("abcdefghij"[int(digit)] for digit in str(n)) for n in range(count))
    body = (f"{word}: {f'explica {word} con un ejemplo ' * 5}." for word in words)
    lines = [Line(1, "Glosario", 20), *(Line(1 + n // 40, text, 10) for n, text in enumerate(body))]
    sections = split_sections(lines)
    assert [line for s in sections for line in s.body.split("\n")] == [line.text for line in lines[1:]]
    if count >= 60:
        assert [s.path for s in sections] == [f"Glosario (parte {n} de {len(sections)})" for n in range(1, len(sections) + 1)]
        assert len(sections) > 1 and all(1_000 <= len(s.body) <= 7_000 for s in sections)
        assert sections[0].pages[0] == 1 and sections[-1].pages[1] == lines[-1].page
    else:
        assert [s.path for s in sections] == ["Glosario"]


def test_lines_are_joined_into_paragraphs():
    lines = ["La informa\xad", "ción es", "pública.", "Otro párrafo:", "a) uno"]
    assert join_lines(lines) == "La información es pública.\nOtro párrafo:\na) uno"


def test_characters_that_break_storage_or_search_are_cleaned():
    assert _clean("\ud835\udc43 = 1") == "𝑃 = 1"
    assert _clean("mitad \ud835") == "mitad \ufffd"
    assert _clean("Ámbito\xa0territorial.\xad Sin\x00 per\xadjuicio") == "Ámbito territorial.- Sin perjuicio"


def test_bullets_of_symbol_fonts_become_plain_ones():
    assert _clean("\uf0b7 Uno \uf0a7 dos \uf123 tres") == "• Uno ▪ dos tres"


def test_pdf_without_structure_has_one_section_per_page(tmp_path):
    file = tmp_path / "plano.pdf"
    numbers = ["uno", "dos", "tres", "cuatro"]
    pages = [
        [("Empresa S.A.", 10), *((f"Línea {letter} de la hoja {name}.", 10) for letter in "abcd"),
         ("Firma del responsable:", 10), *((f"Línea {letter} de la hoja {name}.", 10) for letter in "efgh"),
         (f"Página {number} de 4", 10)]
        for number, name in enumerate(numbers, 1)
    ]
    file.write_bytes(make_pdf(pages))
    sections = read_pdf(file).sections
    assert [(s.path, s.pages) for s in sections] == [(f"Página {n}", (n, n)) for n in range(1, 5)]
    assert sections[1].body.startswith("Línea a de la hoja dos.")
    assert not any("Empresa" in s.body or "Página" in s.body for s in sections)
    assert all("Firma del responsable:" in s.body for s in sections)  # Repeated, but not at an edge


@pytest.mark.parametrize(
    "content, reason", [
        (b"not a pdf", "damaged"),
        (make_pdf([[], [("hola", 10)]]), "OCR"),
        (make_pdf([]), "damaged|OCR"),
        (make_pdf([[("Cabecera repetida de la empresa", 10)]] * 4), "besides headers"),
    ],
)
def test_unreadable_files_say_why(tmp_path, content, reason):
    file = tmp_path / "malo.pdf"
    file.write_bytes(content)
    with pytest.raises(UnreadableDocument, match=reason):
        read_pdf(file)


def test_oversized_files_are_rejected_before_opening(tmp_path, monkeypatch):
    monkeypatch.setattr("docuparse.parsers.common.MAX_BYTES", 10)
    file = tmp_path / "grande.pdf"
    file.write_bytes(b"x" * 11)
    with pytest.raises(UnreadableDocument, match="larger"):
        read_pdf(file)


def test_tools_show_the_pages(db, clients):
    sections = split_sections([Line(1 + number // 8, text) for number, text in enumerate(LAW)])
    put_document(db, clients["casa-nogal"], "general", "ley", "Ley", sections)
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    found = json.loads(tools.search(db, ["decisión basada en máquinas"], documents=["ley"]))["results"][0]
    assert found["pages"] == "1-2"
    assert json.loads(tools.read(db, found["id"]))["pages"] == "1-2"
