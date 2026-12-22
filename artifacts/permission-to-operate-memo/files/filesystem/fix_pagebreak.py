with open("generate_enhanced_memo.py", "r") as f:
    code = f.read()

code = code.replace('add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")\n    doc.add_page_break()', 'doc.add_page_break()\n    add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")')

with open("generate_enhanced_memo.py", "w") as f:
    f.write(code)

