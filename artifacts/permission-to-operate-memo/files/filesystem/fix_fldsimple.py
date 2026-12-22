with open("generate_enhanced_memo.py", "r") as f:
    text = f.read()

old_footer = '''        fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls('w'))
        fp._p.append(fld1)
        frun2 = fp.add_run(' of ')
        frun2.font.name = 'Calibri'
        frun2.font.size = Pt(8.5)
        frun2.font.color.rgb = RGBColor(120, 120, 120)
        fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"/>' % nsdecls('w'))
        fp._p.append(fld2)'''

new_footer = '''        fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:color w:val="787878"/><w:sz w:val="17"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>' % nsdecls('w'))
        fp._p.append(fld1)
        frun2 = fp.add_run(' of ')
        frun2.font.name = 'Calibri'
        frun2.font.size = Pt(8.5)
        frun2.font.color.rgb = RGBColor(120, 120, 120)
        fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:color w:val="787878"/><w:sz w:val="17"/></w:rPr><w:t>12</w:t></w:r></w:fldSimple>' % nsdecls('w'))
        fp._p.append(fld2)'''

text = text.replace(old_footer, new_footer)

with open("generate_enhanced_memo.py", "w") as f:
    f.write(text)

