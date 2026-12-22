import docx

doc = docx.Document('/filesystem/CFDME-2025-041_resolution_note_revA.docx')
# Remove all page breaks
for p in doc.paragraphs:
    for r in p.runs:
        if r._r.xpath('./w:br[@w:type="page"]'):
            for elem in r._r.xpath('./w:br[@w:type="page"]'):
                r._r.remove(elem)

doc.save('/filesystem/test_no_breaks.docx')
