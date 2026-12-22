import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
import subprocess
import pypdf

doc = docx.Document()
section = doc.sections[0]
footer = section.footer
p = footer.paragraphs[0]

run1 = p.add_run("Doc | Page ")
fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple>' % nsdecls('w'))
p._p.append(fld1)
run2 = p.add_run(" of ")
fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"><w:r><w:t>2</w:t></w:r></w:fldSimple>' % nsdecls('w'))
p._p.append(fld2)

doc.add_paragraph("Page 1 body")
doc.add_page_break()
doc.add_paragraph("Page 2 body")

doc.save("/tmp/test_fld.docx")
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "/tmp/test_fld.docx", "--outdir", "/tmp"])
reader = pypdf.PdfReader("/tmp/test_fld.pdf")
print("Page 1:", reader.pages[0].extract_text()[:60])
print("Page 2:", reader.pages[1].extract_text()[:60])
