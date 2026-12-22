import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import subprocess

doc = docx.Document()
section = doc.sections[0]
footer = section.footer
p = footer.paragraphs[0]
p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

run = p.add_run("Test Document  |  Page ")
fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls('w'))
p._p.append(fld1)
run2 = p.add_run(" of ")
fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"/>' % nsdecls('w'))
p._p.append(fld2)

p2 = doc.add_paragraph("Hello world page 1")
doc.add_page_break()
p3 = doc.add_paragraph("Hello world page 2")

doc.save("/tmp/test_simple.docx")
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "/tmp/test_simple.docx", "--outdir", "/tmp"])

import pypdf
reader = pypdf.PdfReader('/tmp/test_simple.pdf')
for i, page in enumerate(reader.pages):
    print(f"Page {i+1} text:")
    print(page.extract_text())

