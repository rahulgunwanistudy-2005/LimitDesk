"""Small OOXML writer for typed numeric, text and formula cells."""
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


@dataclass(frozen=True)
class Formula:
    expression: str
    cached: str | None
    percent: bool = False


@dataclass(frozen=True)
class Amount:
    text: str | None
    style: int = 2

    def numeric(self):
        # Excel stores up to 15 significant digits. Preserve larger amounts as text.
        if self.text and len(''.join(map(str, Decimal(self.text).as_tuple().digits)).rstrip('0')) <= 15:
            return self.text
        return None


def column(index):
    result = ""
    while index:
        index, offset = divmod(index - 1, 26)
        result = chr(65 + offset) + result
    return result


def cell(value, row, col):
    location = f'{column(col)}{row}'
    ref = f'r="{location}"'
    if isinstance(value, Formula):
        cached = f'<v>{escape(value.cached)}</v>' if value.cached is not None else "<v/>"
        return f'<c {ref} s="{3 if value.percent else 2}"><f>{escape(value.expression)}</f>{cached}</c>'
    if isinstance(value, Amount):
        number = value.numeric()
        if number is not None:
            return f'<c {ref} s="{value.style}"><v>{number}</v></c>'
        value = value.text
    if type(value) is int:
        return f'<c {ref}><v>{value}</v></c>'
    if value is None:
        return ""
    style = ' s="1"' if row == 1 else ""
    return f'<c {ref}{style} t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'


def sheet_xml(headers, rows, widths):
    end = f"{column(len(headers))}{len(rows) + 1}"
    yield f'{DECL}<worksheet xmlns="{MAIN}"><dimension ref="A1:{end}"/>'
    yield (
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
        'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>'
    )
    for index, width in enumerate(widths, 1):
        yield f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>'
    yield "</cols><sheetData>"
    for i, row in enumerate([headers, *rows], 1):
        contents = "".join(cell(value, i, j) for j, value in enumerate(row, 1))
        yield f'<row r="{i}">{contents}</row>'
    yield f'</sheetData><autoFilter ref="A1:{end}"/></worksheet>'


STYLES = f'''{DECL}<styleSheet xmlns="{MAIN}">
<numFmts count="2"><numFmt numFmtId="164" formatCode="#,##0.00;[Red](#,##0.00);0.00"/><numFmt numFmtId="165" formatCode="0.00000000"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF263D36"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="10" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''


def workbook(sheets):
    output = BytesIO()
    names = list(sheets)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
        with_types = "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(names) + 1)
        )
        archive.writestr("[Content_Types].xml",
            f'{DECL}<Types xmlns="{CONTENT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            f'{with_types}</Types>')
        archive.writestr("_rels/.rels",
            f'{DECL}<Relationships xmlns="{PACKAGE}"><Relationship Id="rId1" Type="{OFFICE}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        tabs = "".join(f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(names, 1))
        archive.writestr("xl/workbook.xml",
            f'{DECL}<workbook xmlns="{MAIN}" xmlns:r="{OFFICE}"><sheets>{tabs}</sheets>'
            '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        links = "".join(
            f'<Relationship Id="rId{i}" Type="{OFFICE}/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(names) + 1)
        )
        archive.writestr("xl/_rels/workbook.xml.rels",
            f'{DECL}<Relationships xmlns="{PACKAGE}">{links}<Relationship Id="rIdStyles" Type="{OFFICE}/styles" Target="styles.xml"/></Relationships>')
        archive.writestr("xl/styles.xml", STYLES)
        for i, values in enumerate(sheets.values(), 1):
            with archive.open(f"xl/worksheets/sheet{i}.xml", "w") as file:
                for part in sheet_xml(*values):
                    file.write(part.encode())
    return output.getvalue()
