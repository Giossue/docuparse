import zipfile

import pytest

from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.files import read_file

NS = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    ' xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
    ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
KIND = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def shape(*paragraphs, role=None):
    holder = f'<p:ph type="{role}"/>' if role else ""
    text = "".join(f"<a:p><a:r><a:t>{paragraph}</a:t></a:r></a:p>" for paragraph in paragraphs)
    return f"<p:sp><p:nvSpPr><p:nvPr>{holder}</p:nvPr></p:nvSpPr><p:txBody>{text}</p:txBody></p:sp>"


def table(*rows):
    cells = "".join(
        f"<a:tr>{''.join(f'<a:tc><a:txBody><a:p><a:r><a:t>{cell}</a:t></a:r></a:p></a:txBody></a:tc>' for cell in row)}</a:tr>"
        for row in rows
    )
    return f"<p:graphicFrame><p:nvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr><a:graphic><a:tbl>{cells}</a:tbl></a:graphic></p:graphicFrame>"


@pytest.fixture
def slides(tmp_path):
    def build(*pages, notes=None, diagram=None, hidden=(), order=None):
        file = tmp_path / "clase.pptx"
        order = order or range(1, len(pages) + 1)
        with zipfile.ZipFile(file, "w") as archive:
            ids = "".join(f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in order)
            archive.writestr("ppt/presentation.xml", f"<p:presentation {NS}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>")
            links = "".join(
                f'<Relationship Id="rId{n}" Type="{KIND}/slide" Target="slides/slide{n}.xml"/>' for n in range(1, len(pages) + 1)
            )
            archive.writestr("ppt/_rels/presentation.xml.rels", f"<Relationships>{links}</Relationships>")
            for n, page in enumerate(pages, 1):
                show = ' show="0"' if n in hidden else ""
                archive.writestr(f"ppt/slides/slide{n}.xml", f"<p:sld {NS}{show}><p:cSld><p:spTree>{page}</p:spTree></p:cSld></p:sld>")
            extra = ""
            if notes:
                extra += f'<Relationship Id="n" Type="{KIND}/notesSlide" Target="../notesSlides/notesSlide1.xml"/>'
                body = shape(notes, role="body") + shape("1", role="sldNum")
                archive.writestr("ppt/notesSlides/notesSlide1.xml", f"<p:notes {NS}><p:cSld><p:spTree>{body}</p:spTree></p:cSld></p:notes>")
            if diagram:
                extra += f'<Relationship Id="d" Type="{KIND}/diagramData" Target="/ppt/diagrams/data1.xml"/>'
                archive.writestr("ppt/diagrams/data1.xml", f"<x {NS}><a:p><a:r><a:t>{diagram}</a:t></a:r></a:p></x>")
            if extra:
                archive.writestr("ppt/slides/_rels/slide1.xml.rels", f"<Relationships>{extra}</Relationships>")
        return file

    return build


def test_each_slide_is_a_section_with_its_title_number_table_and_notes(slides):
    file = slides(
        shape("Punto uno", "Punto dos") + shape("La célula", role="title") + shape("Pie", role="ftr") + shape("7", role="sldNum"),
        f"<p:grpSp>{shape('Dentro de un grupo')}</p:grpSp>" + table(("Parte", "Función"), ("Núcleo", "Dirige")),
        notes="Pedir ejemplos", diagram="Membrana",
    )  # fmt: skip
    sections, warnings = read_file(file)
    assert [(s.path, s.body, s.pages) for s in sections] == [
        ("Diapositiva 1. La célula", "Punto uno\nPunto dos\nMembrana\nNotas del orador: Pedir ejemplos", (1, 1)),
        ("Diapositiva 2. Dentro de un grupo", "Dentro de un grupo\nParte | Función\nNúcleo | Dirige", (2, 2)),
    ]
    assert warnings == []


def test_slides_follow_the_order_of_the_presentation_and_what_is_left_out_is_said(slides):
    file = slides(shape("Uno"), "<p:pic/>", shape("Solo título", role="ctrTitle"), hidden=(1,), order=(3, 2, 1))
    sections, warnings = read_file(file)
    assert [(s.path, s.body) for s in sections] == [("Diapositiva 1. Solo título", "Solo título"), ("Diapositiva 3", "Uno")]
    assert "left out: 2" in warnings[0] and "hidden slides were added: 3" in warnings[1]


def test_a_slide_without_title_is_named_by_its_first_own_text(slides):
    pages = [shape("Ministerio de Salud", str(n), "x" * 200, f"Tema número {n}", "Más texto") for n in range(1, 5)]
    sections, _ = read_file(slides(*pages))
    assert [s.path for s in sections] == [f"Diapositiva {n}. Tema número {n}" for n in range(1, 5)]
    assert all("Tema número" in s.body and "Ministerio de Salud" in s.body for s in sections)


def test_presentations_that_cannot_be_read_say_why(slides, tmp_path):
    with pytest.raises(UnreadableDocument, match="only images"):
        read_file(slides("<p:pic/>"))
    broken = tmp_path / "x.pptx"
    broken.write_bytes(b"no")
    with pytest.raises(UnreadableDocument, match="damaged, protected or is not a PowerPoint"):
        read_file(broken)
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("ppt/presentation.xml", f'<!DOCTYPE x [<!ENTITY a "b">]><p:presentation {NS}/>')
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_file(broken)
    old = tmp_path / "vieja.ppt"
    old.write_bytes(b"x")
    with pytest.raises(UnreadableDocument, match=r"save it as \.pptx"):
        read_file(old)


def text(tmp_path, content, name="nota.md"):
    file = tmp_path / name
    file.write_bytes(content if isinstance(content, bytes) else content.encode())
    return [(section.path, section.body) for section in read_file(file).sections]


def test_markdown_headings_give_the_structure(tmp_path):
    content = """# Manual

Intro.

## Horario ##
De 9 a 5.

### Sábados
Cerrado.

Envíos
------
```sh
# esto no es un título
```
"""
    assert text(tmp_path, content) == [
        ("Inicio", "Manual\nIntro."),
        ("Horario", "De 9 a 5."),
        ("Horario > Sábados", "Cerrado."),
        ("Envíos", "```sh\n# esto no es un título\n```"),
    ]


def test_plain_text_uses_its_articles_or_is_split_in_parts(tmp_path):
    law = "Ley corta\n" + "\n".join(f"Art. {n}.- Tema {n}.- Texto del artículo {n}." for n in range(1, 7))
    paths = [path for path, _ in text(tmp_path, law, "ley.txt")]
    assert paths[-1] == "Art. 6. Tema 6"
    long = "\n".join(f"Línea {n} con algo de texto para ocupar espacio." for n in range(200))
    parts = text(tmp_path, long, "largo.txt")
    assert [path for path, _ in parts] == [f"Parte {n}" for n in range(1, len(parts) + 1)] and len(parts) > 2
    assert "\n".join(body for _, body in parts) == long


@pytest.mark.parametrize(
    "content, warned",
    [("Año\n".encode("utf-8-sig"), False), ("Año\n".encode("utf-16"), False), ("Año\n".encode("cp1252"), True)],
)
def test_text_in_other_encodings_is_read(tmp_path, content, warned):
    file = tmp_path / "a.txt"
    file.write_bytes(content)
    sections, warnings = read_file(file)
    assert sections[0].body == "Año" and bool(warnings) == warned


@pytest.mark.parametrize("content", [b"", b" \n", b"\x89PNG\0\0\x01\x02", b"\xff\xfe\x00"])
def test_files_that_are_not_text_are_refused(tmp_path, content):
    with pytest.raises(UnreadableDocument, match="not a text file|empty"):
        text(tmp_path, content, "a.txt")


def test_an_excel_file_named_csv_is_explained(tmp_path):
    file = tmp_path / "precios.csv"
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("xl/workbook.xml", "")
    with pytest.raises(UnreadableDocument, match=r"rename it, perhaps to \.xlsx"):
        read_file(file)


def table_of(tmp_path, content, name="precios.csv"):
    file = tmp_path / name
    file.write_bytes(content if isinstance(content, bytes) else content.encode())
    sections, warnings = read_file(file)
    (section,) = sections
    return section, warnings


@pytest.mark.parametrize("separator", [",", ";", "\t", "|"])
def test_csv_becomes_a_typed_table(tmp_path, separator):
    rows = [("Código", "Producto", "Precio", "Alta"), ("0012", "Lápiz HB", "0.50", "31/01/2026"), ("0013", "Goma", "1.25", "05/02/2026"),
            ("0014", "Regla", "", "06/02/2026")]  # fmt: skip
    section, _ = table_of(tmp_path, "\n".join(separator.join(row) for row in rows))
    assert section.path == "precios"
    assert [tuple(column) for column in section.table.columns] == [
        ("Código", "text"), ("Producto", "text"), ("Precio", "number"), ("Alta", "date")
    ]  # fmt: skip
    assert section.table.rows[0] == ["0012", "Lápiz HB", 0.5, "2026-01-31"] and section.table.rows[2][2] is None


@pytest.mark.parametrize(
    "values, expected",
    [
        (["1.234,50", "3,20"], [1234.5, 3.2]),
        (["1,234.50", "$3.20"], [1234.5, 3.2]),
        (["1500", "20"], [1500, 20]),
        (["$ 15", "-3"], [15, -3]),
        (["1.234", "5.678"], ["1.234", "5.678"]),  # Thousands or decimals? It is not guessed
        (["1.234", "5.6"], [1.234, 5.6]),
        (["0991234567", "022345678"], ["0991234567", "022345678"]),
        (["1234567890123456", "1"], ["1234567890123456", "1"]),
        (["12", "doce"], ["12", "doce"]),
    ],
)
def test_numbers_in_a_csv_are_read_only_when_they_are_clear(tmp_path, values, expected):
    section, _ = table_of(tmp_path, "Nombre;Valor\n" + "\n".join(f"n{n};{value}" for n, value in enumerate(values)))
    assert [row[1] for row in section.table.rows] == expected


def test_csv_keeps_quoted_text_titles_and_windows_accents(tmp_path):
    content = 'Lista de precios;;\nProducto;Descripción;Precio\n"Mesa; roble";"Dice ""alta""";540\nSilla;Haya;130\n'
    section, warnings = table_of(tmp_path, content.encode("cp1252"))
    assert section.path == "precios > Lista de precios" and "Windows-1252" in warnings[0]
    assert section.table.rows == [["Mesa; roble", 'Dice "alta"', 540], ["Silla", "Haya", 130]]
