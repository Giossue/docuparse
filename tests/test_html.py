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
