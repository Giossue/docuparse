import pytest

from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.files import read_file


def test_article_keeps_headings_and_ignores_navigation_and_hidden_text(tmp_path):
    page = tmp_path / "informe.html"
    page.write_text(
        """<!doctype html><html><head><title>Metadata</title></head><body>
        <nav><ul><li><a href="https://example.invalid/menu">Menú</a></li></ul></nav>
        <article><h1>Informe</h1><p>Resumen del mes.</p>
        <h2>Resultados <em>locales</em></h2><p>Diez &amp; veinte.</p>
        <p hidden><em>Texto oculto</em></p><span aria-hidden="true">Decoración</span>
        <div style="color: red; display: none !important">Otro texto oculto</div>
        <script>document.write("Texto de script")</script><style>p {color: red}</style>
        <img src="https://example.invalid/example.png"><p>Fin del informe.</p>
        </article></body></html>""",
        encoding="utf-8",
    )
    sections, warnings = read_file(page)
    assert [(section.path, section.body) for section in sections] == [
        ("Informe", "Resumen del mes."),
        ("Informe > Resultados locales", "Diez & veinte.\nFin del informe."),
    ]
    assert warnings == []


def test_law_without_html_headings_uses_article_boundaries(tmp_path):
    page = tmp_path / "acuerdo.html"
    page.write_text("<p>Art. 1.- Ámbito del acuerdo.</p><p>Art. 2.- Entra en vigor hoy.</p>", encoding="utf-8")
    sections, _ = read_file(page)
    assert [(section.path, section.body) for section in sections] == [
        ("Art. 1", "Art. 1.- Ámbito del acuerdo."),
        ("Art. 2", "Art. 2.- Entra en vigor hoy."),
    ]


def test_saved_table_keeps_row_boundaries_and_declared_encoding(tmp_path):
    page = tmp_path / "tarifas.htm"
    page.write_bytes(
        """<meta http-equiv="Content-Type" content="text/html; charset=windows-1252">
        <h1>Tarifas</h1><table><tr><th>Región</th><th>Importe</th></tr>
        <tr><td>Peña</td><td>€ 30</td></tr></table>""".encode("cp1252")
    )
    sections, warnings = read_file(page)
    assert [(section.path, section.body) for section in sections] == [
        ("Tarifas", "Región | Importe\nPeña | € 30"),
    ]
    assert warnings == []


def test_page_with_no_visible_text_reports_an_empty_file(tmp_path):
    page = tmp_path / "sin-texto.html"
    page.write_text("<head><title>Invisible</title></head><nav>Menú</nav><p hidden>Oculto</p>", encoding="utf-8")
    with pytest.raises(UnreadableDocument, match="sin-texto.html is empty"):
        read_file(page)


@pytest.mark.parametrize("source", [
    "<h1>A</h1><p hidden>x<p>Visible</p>",
    "<h1>A</h1><ul><li hidden>x<li>Visible</ul>",
    "<head><title>Metadata</title><body><p>Visible</p>",
    "<head><title>Metadata</title><p>Visible</p>",
])
def test_optional_end_tags_preserve_visible_text(tmp_path, source):
    page = tmp_path / "visible.html"
    page.write_text(source, encoding="utf-8")
    sections, warnings = read_file(page)
    assert [section.body for section in sections] == ["Visible"]
    assert warnings == []


def test_law_with_page_title_keeps_article_boundaries(tmp_path):
    page = tmp_path / "acuerdo.html"
    page.write_text("<h1>Acuerdo</h1><p>Art. 1.- Ámbito.</p><p>Art. 2.- Vigencia.</p>", encoding="utf-8")
    sections, _ = read_file(page)
    assert [(section.path, section.body) for section in sections] == [
        ("Acuerdo > Art. 1", "Art. 1.- Ámbito."),
        ("Acuerdo > Art. 2", "Art. 2.- Vigencia."),
    ]


@pytest.mark.parametrize("charset", ["undefined", "not-a-codec"])
def test_unusable_declared_encoding_has_document_error(tmp_path, charset):
    page = tmp_path / "encoding.html"
    page.write_text(f'<meta charset="{charset}"><p>Example.</p>', encoding="utf-8")
    with pytest.raises(UnreadableDocument, match=f"encoding.html could not be decoded as {charset}"):
        read_file(page)


@pytest.mark.parametrize("charset", ["ISO-8859-1", "latin1", "us-ascii", "x-cp1252"])
def test_legacy_html_charset_labels_decode_windows_punctuation(tmp_path, charset):
    page = tmp_path / "precios.html"
    page.write_bytes(f'<meta charset="{charset}"><p>“Peña” — € 30</p>'.encode("cp1252"))

    sections, warnings = read_file(page)

    assert [section.body for section in sections] == ["“Peña” — € 30"]
    assert warnings == []


def test_nested_table_stays_in_its_outer_cell(tmp_path):
    page = tmp_path / "tabla.html"
    page.write_text(
        "<h1>Tarifas</h1><table><tr><td>Peña</td><td>Details"
        "<table><tr><td>Daily</td><td>€ 30</td></tr></table>"
        "including tax</td><td>Available</td></tr></table>",
        encoding="utf-8",
    )

    sections, warnings = read_file(page)

    assert [section.body for section in sections] == ["Peña | Details Daily € 30 including tax | Available"]
    assert warnings == []
