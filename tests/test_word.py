import zipfile

import pytest

from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.files import read_file
from docuparse.parsers.structure import Line, split_sections
from docuparse.parsers.word import read_word

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
NS += ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def run(text, bold=False):
    return f'<w:r><w:rPr>{"<w:b/>" if bold else ""}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def p(*runs, style=None, number=None, outline=None):
    """A paragraph; `number` is (list, level)."""
    inner = "".join(piece if piece.startswith("<") else run(piece) for piece in runs)
    properties = f'<w:pStyle w:val="{style}"/>' if style else ""
    if number:
        properties += f'<w:numPr><w:ilvl w:val="{number[1]}"/><w:numId w:val="{number[0]}"/></w:numPr>'
    if outline is not None:
        properties += f'<w:outlineLvl w:val="{outline}"/>'
    return f"<w:p><w:pPr>{properties}</w:pPr>{inner}</w:p>"


def b(text, **options):
    return p(run(text, bold=True), **options)


def levels(*formats, start=1):
    return "".join(
        f'<w:lvl w:ilvl="{n}"><w:start w:val="{start if n == 0 else 1}"/><w:numFmt w:val="{kind}"/>'
        f'<w:lvlText w:val="{text}"/></w:lvl>'
        for n, (kind, text) in enumerate(formats)
    )


@pytest.fixture
def word(tmp_path):
    def build(*body, name="doc.docx", **parts):
        file = tmp_path / name
        with zipfile.ZipFile(file, "w") as archive:
            archive.writestr("word/document.xml", f"<w:document {NS}><w:body>{''.join(body)}</w:body></w:document>")
            for part, xml in parts.items():
                archive.writestr(f"word/{part}.xml", f"<w:{part} {NS}>{xml}</w:{part}>")
        return file

    return build


def read(file):
    return [(section.path, section.body) for section in read_word(file).sections]


def test_heading_styles_in_any_language_give_the_structure(word):
    styles = (
        '<w:style w:type="paragraph" w:styleId="Ttulo1"><w:name w:val="heading 1"/>'
        '<w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Mio"><w:basedOn w:val="Ttulo1"/>'
        '<w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="TDC1"><w:name w:val="toc 1"/></w:style>'
    )
    body = [p("Políticas 3", style="TDC1"), p("Políticas", style="Ttulo1"), p("Texto."), b("Negrita suelta"),
            p("Plazos", style="Mio"), p("Un mes."), p("Final", style="Ttulo1"), p("Fin.")]
    assert read(word(*body, styles=styles)) == [
        ("Políticas", "Texto.\nNegrita suelta"), ("Políticas > Plazos", "Un mes."), ("Final", "Fin."),
    ]


def test_without_styles_short_bold_paragraphs_are_headings(word):
    body = [b("MANUAL INTERNO"), p("Presentación."), b("OBJETIVOS"), p("Uno."), b("1. Alcance"), p("Dos."),
            b("1.1 Detalle"), p("Tres."), b("Esta frase entera va en negrita."), p(run("Nota: ", True), "cuatro."),
            b("Sin contenido"), b("Anexo 1. Formatos."), p("Cinco.")]
    assert read(word(*body)) == [
        ("Inicio", "MANUAL INTERNO\nPresentación."),
        ("OBJETIVOS", "Uno."),
        ("OBJETIVOS > 1. Alcance", "Dos."),
        ("OBJETIVOS > 1. Alcance > 1.1 Detalle", "Tres.\nEsta frase entera va en negrita.\nNota: cuatro."),
        ("OBJETIVOS > Sin contenido", "Sin contenido"),
        ("Anexo 1. Formatos.", "Cinco."),
    ]


def test_automatic_numbers_are_worked_out(word):
    numbering = (
        f'<w:abstractNum w:abstractNumId="7">{levels(("decimal", "%1."), ("decimal", "%1.%2"), start=2)}</w:abstractNum>'
        f'<w:abstractNum w:abstractNumId="8">{levels(("lowerLetter", "%1)"), ("lowerRoman", "%2."))}</w:abstractNum>'
        f'<w:abstractNum w:abstractNumId="9">{levels(("bullet", "·"))}</w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="7"/></w:num>'
        '<w:num w:numId="2"><w:abstractNumId w:val="8"/></w:num>'
        '<w:num w:numId="3"><w:abstractNumId w:val="8"/>'
        '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>'
        '<w:num w:numId="4"><w:abstractNumId w:val="9"/></w:num>'
    )
    order = [(1, 1), (1, 1), (1, 0), (1, 1), (2, 0), (2, 1), (2, 1), (2, 0), (3, 0), (4, 0), (0, 0), (99, 0)]
    [(_, text)] = read(word(*(p("x", number=item) for item in order), numbering=numbering))
    expected = ["2.1", "2.2", "3.", "3.1", "a)", "i.", "ii.", "b)", "a)", "-", "", ""]
    assert text.split("\n") == [f"{number} x".strip() for number in expected]


CONTRACT = [
    "CONTRATO DE SERVICIOS",
    "CLÁUSULA PRIMERA.- ANTECEDENTES: La empresa necesita transporte.",
    "CLÁUSULA SEGUNDA.- OBJETO.- El proveedor entrega.",
    "Según la cláusula primera, se paga aparte.",
    "Cláusula Tercera: Precio. Son 100 dólares.",
    "CLÁUSULA DÉCIMA PRIMERA.- el plazo es de un año",
]


def test_contracts_are_split_by_clauses_in_word_and_pdf(word):
    expected = [
        "Inicio",
        "CLÁUSULA PRIMERA. ANTECEDENTES",
        "CLÁUSULA SEGUNDA. OBJETO",
        "Cláusula Tercera. Precio",
        "CLÁUSULA DÉCIMA PRIMERA",
    ]
    sections = read(word(*map(p, CONTRACT)))
    assert [path for path, _ in sections] == expected
    assert sections[2][1] == "\n".join(CONTRACT[2:4])
    assert [s.path for s in split_sections([Line(1, text) for text in CONTRACT])] == expected


def test_clauses_named_only_by_a_capital_ordinal(word):
    body = [p("PRIMERA.- PARTES.- Ana y Luis."), p("SEGUNDA.- Objeto: vender."), p("TERCERA: PRECIO. Cien."),
            p("Primera vez que ocurre.")]
    assert [path for path, _ in read(word(*body))] == ["PRIMERA. PARTES", "SEGUNDA. Objeto", "TERCERA. PRECIO"]


def test_nothing_visible_is_lost_and_nothing_deleted_comes_back(word):
    table = "<w:tbl>" + "".join(
        f"<w:tr>{''.join(f'<w:tc>{p(cell)}</w:tc>' for cell in row)}</w:tr>" for row in (["Mes", "Total"], ["Enero", "5"])
    ) + "</w:tbl>"
    box = "<w:r><mc:AlternateContent><mc:Choice>{0}</mc:Choice><mc:Fallback>{0}</mc:Fallback></mc:AlternateContent></w:r>"
    body = [
        p("Pago en ", "<w:ins>" + run("30") + "</w:ins>", "<w:del><w:r><w:delText>15</w:delText></w:r></w:del>", " días",
          '<w:r><w:footnoteReference w:id="2"/></w:r>'),
        f"<w:sdt><w:sdtContent>{p('Dentro de un control')}</w:sdtContent></w:sdt>",
        table,
        p(box.format(p("Recuadro"))),
        p("Fin", '<w:r><w:tab/><w:t>del texto</w:t><w:commentReference w:id="1"/></w:r>'),
    ]
    notes = f'<w:footnote w:id="2">{p("Hábiles.")}</w:footnote>'
    file = word(*body, footnotes=notes)
    assert read(file) == [(
        "Parte 1",
        "Pago en 30 días [Nota: Hábiles.]\nDentro de un control\nMes | Total\nEnero | 5\nRecuadro\nFin del texto",
    )]
    assert read_word(file).warnings == [
        "it has tracked changes: read as if all were accepted", "its comments were not added",
    ]


def test_long_text_without_headings_is_cut_between_paragraphs(word):
    texts = [f"Párrafo {n} " + "x" * 900 for n in range(10)]
    sections = read(word(*map(p, texts)))
    assert [path for path, _ in sections] == ["Parte 1", "Parte 2", "Parte 3", "Parte 4"]
    assert "\n".join(body for _, body in sections).split("\n") == texts


def test_unusable_files_say_why(word, tmp_path):
    old = tmp_path / "viejo.doc"
    old.write_bytes(b"x")
    with pytest.raises(UnreadableDocument, match="save it as .docx"):
        read_file(old)
    with pytest.raises(UnreadableDocument, match="no text"):
        read_word(word())
    bomb = tmp_path / "bomba.docx"
    with zipfile.ZipFile(bomb, "w") as archive:
        entity = '<!DOCTYPE x [<!ENTITY a "b">]>'
        archive.writestr("word/document.xml", f"{entity}<w:document {NS}><w:body>&a;</w:body></w:document>")
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_word(bomb)


def test_isolated_reading_gives_the_same(word):
    file = word(b("TÍTULO"), b("A"), p("Uno."), b("B"), p("Dos."))
    assert read_file(file) == read_word(file)


def test_a_document_made_of_pictures_is_added_with_a_warning(word):
    picture = '<w:drawing><a:blip xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/></w:drawing>'
    assert "2 images" in read_word(word(p("Acuerdo"), p(picture), p(picture))).warnings[0]
    assert read_word(word(p("Texto suficiente. " * 100), p(picture))).warnings == []
