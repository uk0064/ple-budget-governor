with open("generate_enhanced_memo.py", "r") as f:
    lines = f.readlines()

new_lines = []
skip = False
for line in lines:
    if "fldChar1 = OxmlElement('w:fldChar')" in line:
        skip = True
        new_lines.append("        fld1 = parse_xml(r'<w:fldSimple %s w:instr=\"PAGE\"/>' % nsdecls('w'))\n")
        new_lines.append("        fp._p.append(fld1)\n")
        new_lines.append("        frun2 = fp.add_run(' of ')\n")
        new_lines.append("        frun2.font.name = 'Calibri'\n")
        new_lines.append("        frun2.font.size = Pt(8.5)\n")
        new_lines.append("        frun2.font.color.rgb = RGBColor(120, 120, 120)\n")
        new_lines.append("        fld2 = parse_xml(r'<w:fldSimple %s w:instr=\"NUMPAGES\"/>' % nsdecls('w'))\n")
        new_lines.append("        fp._p.append(fld2)\n")
    elif skip and "fp._p.append(fld6)" in line:
        skip = False
        continue
    elif not skip:
        new_lines.append(line)

with open("generate_enhanced_memo.py", "w") as f:
    f.writelines(new_lines)

