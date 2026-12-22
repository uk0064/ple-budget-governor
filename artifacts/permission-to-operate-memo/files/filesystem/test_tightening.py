with open("generate_enhanced_memo.py", "r") as f:
    code = f.read()

# Let's adjust spacing slightly:
# default space_after from 6 to 4 in add_para
code = code.replace("space_after=6", "space_after=4")
# default space_before from 14 to 12 in add_heading_1
code = code.replace("space_before=Pt(14)", "space_before=Pt(11)")
# default space_before from 10 to 8 in add_heading_2
code = code.replace("space_before=Pt(10)", "space_before=Pt(7)")
# ensure Section 7 has keep_with_next
code = code.replace('add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")', 'add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")\n    doc.add_page_break()')

with open("generate_enhanced_memo.py", "w") as f:
    f.write(code)

