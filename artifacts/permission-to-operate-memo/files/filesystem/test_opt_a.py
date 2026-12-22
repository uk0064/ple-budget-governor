with open("build_final_memo.py") as f:
    text = f.read()

# Add page break before Section 7.0
text = text.replace(
    'add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")',
    'doc.add_page_break()\n    add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")'
)

with open("build_final_memo.py", "w") as f:
    f.write(text)

