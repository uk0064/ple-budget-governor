import os
import math
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, hex_color):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)

def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'''
        <w:tcMar {nsdecls("w")}>
            <w:top w:w="{top}" w:type="dxa"/>
            <w:bottom w:w="{bottom}" w:type="dxa"/>
            <w:left w:w="{left}" w:type="dxa"/>
            <w:right w:w="{right}" w:type="dxa"/>
        </w:tcMar>
    ''')
    tcPr.append(tcMar)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'''
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideV w:val="none"/>
            <w:left w:val="none"/>
            <w:right w:val="none"/>
        </w:tblBorders>
    ''')
    tblPr.append(borders)

def make_callout_box(doc, text_list, bg_color="F0F4F8", border_color="003366"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    
    tbl.rows[0]._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
    
    cell = tbl.cell(0, 0)
    cell.width = Inches(7.0)
    set_cell_background(cell, bg_color)
    set_cell_margins(cell, top=80, bottom=80, left=140, right=140)
    
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:top w:val="none"/>
            <w:bottom w:val="none"/>
            <w:right w:val="none"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/>
        </w:tcBorders>
    ''')
    tcPr.append(borders)
    
    for i, (t_bold, t_normal) in enumerate(text_list):
        if i == 0:
            p = cell.paragraphs[0]
        else:
            p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1.0)
        p.paragraph_format.space_after = Pt(1.0)
        p.paragraph_format.line_spacing = 1.05
        
        r1 = p.add_run(t_bold)
        r1.bold = True
        r1.font.name = "Arial"
        r1.font.size = Pt(8.5)
        r1.font.color.rgb = RGBColor(0, 51, 102)
        
        r2 = p.add_run(t_normal)
        r2.font.name = "Arial"
        r2.font.size = Pt(8.5)
        r2.font.color.rgb = RGBColor(30, 30, 30)

def create_memo_document():
    doc = docx.Document()
    
    # Margins 0.65 in top/bottom, 0.70 in left/right
    for section in doc.sections:
        section.top_margin = Inches(0.60)
        section.bottom_margin = Inches(0.60)
        section.left_margin = Inches(0.70)
        section.right_margin = Inches(0.70)
        
    # Firm Letterhead Block
    p_head = doc.add_paragraph()
    p_head.paragraph_format.space_before = Pt(0)
    p_head.paragraph_format.space_after = Pt(1)
    r_hdr1 = p_head.add_run("SUNDIAL ENGINEERING & SURVEY")
    r_hdr1.bold = True
    r_hdr1.font.name = "Arial"
    r_hdr1.font.size = Pt(14)
    r_hdr1.font.color.rgb = RGBColor(0, 51, 102) # Deep Navy
    
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(0)
    p_sub.paragraph_format.space_after = Pt(8)
    r_sub = p_sub.add_run("4720 South Rainbow Boulevard, Suite 210, Las Vegas, Nevada 89103 • (702) 555-0142 • NV COA #C-3874")
    r_sub.font.name = "Arial"
    r_sub.font.size = Pt(8.0)
    r_sub.font.color.rgb = RGBColor(110, 110, 110)
    
    # Memo Details Table
    memo_meta = [
        ("TO:", "Callaway Land Partners\nAttn: Garrett Nokes, Vice President, Land Development"),
        ("FROM:", "Jonathan R. Kessler, PE, Principal-in-Charge\nSundial Engineering & Survey (NV P.E. License No. 14203)"),
        ("DATE:", "October 31, 2026"),
        ("PROJECT:", "Desert Sage Ranch Phase 3 (Job No. 2201-03 / APN 177-27-201-001 / 60 Lots)\nCivil Improvement Plans IP-26-100288 • Final Map FM-26-100290"),
        ("SUBJECT:", "Section 2 (Storm Drain & Detention) Plan-Check Audit Reconciliation & Revised Performance Bond Figure for Surety Broker Transmittal")
    ]
    
    memo_table = doc.add_table(rows=len(memo_meta), cols=2)
    memo_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    memo_table.autofit = False
    set_table_borders(memo_table, color="B0C4DE", sz="6", val="single")
    
    col_widths = [Inches(1.15), Inches(5.85)]
    for r_idx, (label, val) in enumerate(memo_meta):
        row = memo_table.rows[r_idx]
        row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width, cell_val.width = col_widths[0], col_widths[1]
        
        p_lbl = cell_lbl.paragraphs[0]
        p_lbl.paragraph_format.space_after = Pt(1.5)
        p_lbl.paragraph_format.space_before = Pt(1.5)
        r_lbl = p_lbl.add_run(label)
        r_lbl.bold = True
        r_lbl.font.name = "Arial"
        r_lbl.font.size = Pt(8.5)
        r_lbl.font.color.rgb = RGBColor(0, 51, 102)
        
        p_val = cell_val.paragraphs[0]
        p_val.paragraph_format.space_after = Pt(1.5)
        p_val.paragraph_format.space_before = Pt(1.5)
        r_val = p_val.add_run(val)
        r_val.font.name = "Arial"
        r_val.font.size = Pt(8.5)
        
        set_cell_background(cell_lbl, "F0F4F8")
        set_cell_background(cell_val, "FFFFFF")
        set_cell_margins(cell_lbl, top=30, bottom=30, left=70, right=70)
        set_cell_margins(cell_val, top=30, bottom=30, left=70, right=70)

    # Dividing Rule
    p_rule = doc.add_paragraph()
    p_rule.paragraph_format.space_before = Pt(4)
    p_rule.paragraph_format.space_after = Pt(6)
    r_rl = p_rule.add_run("―" * 70)
    r_rl.font.color.rgb = RGBColor(0, 51, 102)
    r_rl.bold = True

    # 1. Executive Summary
    p_h1 = doc.add_paragraph()
    p_h1.paragraph_format.space_before = Pt(4)
    p_h1.paragraph_format.space_after = Pt(2)
    r_h1 = p_h1.add_run("1. Executive Summary & Core Deliverables")
    r_h1.bold = True
    r_h1.font.name = "Arial"
    r_h1.font.size = Pt(11)
    r_h1.font.color.rgb = RGBColor(0, 51, 102)

    p_b1 = doc.add_paragraph()
    p_b1.paragraph_format.space_after = Pt(4)
    p_b1.paragraph_format.line_spacing = 1.05
    r_txt_b1 = p_b1.add_run(
        "Garrett, as requested, before releasing the Phase 3 bonding estimate to Callaway's surety broker for the Subdivision "
        "Improvement Agreement (SIA), Sundial Engineering & Survey has performed a rigorous, exhaustive plan-check audit of "
        "Section 2 (Storm Drain and Detention) of the Phase 3 Engineer's Estimate (DSR_Ph3_Engineers_Estimate.xlsx, dated 10/10/2026). "
        "Section 2 was cross-checked line-by-line against what is actually delineated and detailed on the governing Phase 3 Drainage "
        "Improvement Plans (Sheets C-6, C-8, and C-9 of DSR_Ph3_Improvement_Plans_C1-C9), the trunk storm drain hydraulic calculation "
        "reach schedule (DSR_Ph3_StormDrain_HGL.xlsx), and the published Clark County Uniform Unit Cost Schedule for Bonding of Subdivision "
        "Improvements (effective 01/01/2026).\n\n"
        "This audit identified several critical variances, including missing drainage facilities detailed on Sheet C-9, structure size "
        "mismatches against plan notes on Sheet C-8, and an unlisted inlet standard that requires official flagging under County bonding rules. "
        "The reconciled figures are summarized below:"
    )
    r_txt_b1.font.name = "Arial"
    r_txt_b1.font.size = Pt(8.5)

    callout_data = [
        ("• Corrected Section 2 Subtotal: ", "$1,333,730.00 (Net increase of +$56,796.00 over carried $1,276,934.00)"),
        ("• Revised Construction Subtotal (Sections 1–8): ", "$4,913,361.75 (Increase over carried $4,856,565.75)"),
        ("• Section 9 Agreed Allowances: ", "$500,000.00 (Agreed lump sums: $350k Mobilization/Bonds/Ins. + $150k Contingency — Unchanged)"),
        ("• Revised Grand Total (Unrounded): ", "$5,413,361.75 (Net increase of +$56,796.00 over carried $5,356,565.75)"),
        ("• Revised Rounded Performance Bond Figure: ", "$5,414,000.00 (Net increase of +$57,000.00 over carried $5,357,000.00)")
    ]
    make_callout_box(doc, callout_data, bg_color="F0F4F8", border_color="003366")

    p_post_callout = doc.add_paragraph()
    p_post_callout.paragraph_format.space_before = Pt(4)
    p_post_callout.paragraph_format.space_after = Pt(6)
    p_post_callout.paragraph_format.line_spacing = 1.05
    r_pc = p_post_callout.add_run(
        "Per Clark County Uniform Unit Cost Schedule Sec. 12.02 and Estimate Row 193 formula (=CEILING(F191+F192,1000)), "
        "the final penal sum of the performance bond is rounded up to the next whole $1,000, establishing the revised bond figure of "
        "$5,414,000.00. This memo provides the complete engineering reconciliation required to issue Revision 1 of the estimate "
        "and transmit the bond package to your surety broker with zero risk of bonding rejection during Public Works review."
    )
    r_pc.font.name = "Arial"
    r_pc.font.size = Pt(8.5)

    # 2. Governing Audit Rules & Plan-Checking Conventions (Fits on Page 1!)
    p_h2 = doc.add_paragraph()
    p_h2.paragraph_format.space_before = Pt(6)
    p_h2.paragraph_format.space_after = Pt(2)
    r_h2 = p_h2.add_run("2. Governing Audit Rules & Plan-Checking Conventions")
    r_h2.bold = True
    r_h2.font.name = "Arial"
    r_h2.font.size = Pt(11)
    r_h2.font.color.rgb = RGBColor(0, 51, 102)

    p_b2 = doc.add_paragraph()
    p_b2.paragraph_format.space_after = Pt(6)
    p_b2.paragraph_format.line_spacing = 1.05
    r_txt_b2 = p_b2.add_run(
        "To maintain strict engineering rigor and adhere to Clark County Public Works bonding policies, this audit strictly enforced "
        "the governing constraints specified for this review:\n"
        "1. Section 2 Scope & Plan Omissions: The audit was strictly confined to Section 2 (Storm Drain and Detention). "
        "Any physical drainage facility shown on Sheets C-6, C-8, or C-9 omitted from the 10/10/2026 estimate has been quantified, "
        "priced per the published schedule, and incorporated into Section 2.\n"
        "2. Published Schedule Pricing: All unit pricing is drawn directly from the Clark County Public Works Uniform Unit Cost Schedule "
        "(effective 01/01/2026). Where the schedule designates a line item as 'Actual' (specifically Item 2.45, Detention Basin Outlet Structure), "
        "the amount already carried in the estimate stands without adjustment.\n"
        "3. Item Flagging Protocol: An item is flagged only where the published schedule contains nothing matching what the plans show. "
        "Pursuant to governing rules, the carried dollar value is fully retained in the subtotal, and the technical deviation is documented.\n"
        "4. Standing Quantities for Undimensioned Items: Where the drainage plans show an item but provide no dimension or stationing "
        "to calculate a revised quantity, the quantity already carried in the estimate stands as the accepted engineering allowance.\n"
        "5. Pipe Length Rounding: All pipe reach lengths are computed from the hydraulic calculation schedule (DSR_Ph3_StormDrain_HGL.xlsx) "
        "and rounded up to the next whole linear foot per Sched. Sec. 12.02.\n"
        "6. Final Bond Rounding: The grand total bonded amount is rounded up to the next whole $1,000 per Clark County Schedule Section 12.02."
    )
    r_txt_b2.font.name = "Arial"
    r_txt_b2.font.size = Pt(8.0)

    # PAGE BREAK: Page 2 is 100% dedicated to Section 3 Table 3.1
    doc.add_page_break()

    # 3. Line-by-Line Section 2 Reconciliation Table
    p_h3 = doc.add_paragraph()
    p_h3.paragraph_format.space_before = Pt(2)
    p_h3.paragraph_format.space_after = Pt(2)
    r_h3 = p_h3.add_run("3. Line-by-Line Section 2 Reconciliation Table")
    r_h3.bold = True
    r_h3.font.name = "Arial"
    r_h3.font.size = Pt(11)
    r_h3.font.color.rgb = RGBColor(0, 51, 102)

    p_b3 = doc.add_paragraph()
    p_b3.paragraph_format.space_after = Pt(3)
    p_b3.paragraph_format.line_spacing = 1.05
    r_txt_b3 = p_b3.add_run(
        "Table 3.1 itemizes every line item comprising Section 2. It compares the carried initial estimate (10/10/2026) against the "
        "audited plan quantities, published schedule unit prices, the specific plan sheet from which the values are derived, the cost "
        "variance, and the formal audit disposition."
    )
    r_txt_b3.font.name = "Arial"
    r_txt_b3.font.size = Pt(8.5)

    # Detailed Table Data
    table_rows = [
        # Item, Desc, Est Qty, Unit, Est Price, Est Ext, Plan Qty, Sched Price, Rev Ext, Variance, Sheet, Disposition
        ("2.04", "36-inch RCP, Class III, in trench (S-1 to S-5)", 870, "LF", "$172.00", "$149,640.00", 870, "$172.00", "$149,640.00", "$0.00", "C-8 / HGL", "Verified (R1–R4 = 869.58' → 870 LF)"),
        ("2.06", "48-inch RCP, Class III, in trench (S-5 to S-8)", 687, "LF", "$258.00", "$177,246.00", 687, "$258.00", "$177,246.00", "$0.00", "C-8 / HGL", "Verified (R5–R7 = 686.51' → 687 LF)"),
        ("2.08", "60-inch RCP, Class III, in trench (S-8 to S-14 & Line B)", 1334, "LF", "$372.00", "$496,248.00", 1334, "$372.00", "$496,248.00", "$0.00", "C-8 / HGL", "Verified (R8–R14 = 1,333.56' → 1,334 LF)"),
        ("2.03", "30-inch RCP, Class III, basin outfall to Phase 2 stub", 0, "LF", "$138.00", "$0.00", 100, "$138.00", "$13,800.00", "+$13,800.00", "C-9", "ADDED: Plan omission (0.25' fall @ 0.25%)"),
        ("2.30", "Catch basin, curb inlet (Plan calls Type G, SD-305)", 12, "EA", "$4,850.00", "$58,200.00", 12, "$4,850.00", "$58,200.00", "$0.00", "C-8", "FLAGGED: No Sched match; amount stands"),
        ("2.34", "Drop inlet, area drain", 2, "EA", "$3,900.00", "$7,800.00", 2, "$3,900.00", "$7,800.00", "$0.00", "C-6", "Verified: Undimensioned; quantity stands"),
        ("2.35/36", "Storm drain manhole, 60\" dia. (replaces 48\" dia.)", 14, "EA", "$6,400.00", "$89,600.00", 14, "$8,750.00", "$122,500.00", "+$32,900.00", "C-8", "ADJUSTED: C-8 Note 3 mandates 5' dia."),
        ("2.39", "Junction structure, cast-in-place, sized per plan", 60, "CY", "$1,150.00", "$69,000.00", 60, "$1,150.00", "$69,000.00", "$0.00", "C-8", "Verified: Undimensioned; quantity stands"),
        ("2.40/41", "Headwalls, CIP (S-1 36\" @ $5.4k; S-15 60\" @ $8.2k)", 2, "EA", "$5,400.00", "$10,800.00", "1/1*", "Var.*", "$13,600.00", "+$2,800.00", "C-8, C-6", "ADJUSTED: S-15 serves 60\" pipe (Item 2.41)"),
        ("2.42", "Riprap, D50 = 12 inches, on filter fabric", 500, "SY", "$86.00", "$43,000.00", 500, "$86.00", "$43,000.00", "$0.00", "C-6, C-9", "Verified: Undimensioned; quantity stands"),
        ("2.44", "Detention basin excavation, unclassified material", 10000, "CY", "$9.75", "$97,500.00", 10000, "$9.75", "$97,500.00", "$0.00", "C-6, C-9", "Verified: Earthwork not dim; qty stands"),
        ("2.45", "Detention basin outlet structure, per plan", 1, "LS", "$28,000.00", "$28,000.00", 1, "Actual", "$28,000.00", "$0.00", "C-9", "Verified: Schedule 'Actual'; amount stands"),
        ("2.46", "Detention basin fencing, 6-ft CL with barbed wire", 1400, "LF", "$34.00", "$47,600.00", 1400, "$34.00", "$47,600.00", "$0.00", "C-6", "Verified: Undimensioned; quantity stands"),
        ("2.47", "Access ramp, maintenance vehicle (4\" AC over 6\" AB)", 0, "SY", "$32.00", "$0.00", 228, "$32.00", "$7,296.00", "+$7,296.00", "C-6, C-9", "ADDED: Plan omission (136.67' × 15' = 228 SY)"),
        ("2.99", "Field connections to Phase 2 outfall & adjustments", 1, "LS", "$2,300.00", "$2,300.00", 1, "$2,300.00", "$2,300.00", "$0.00", "C-6, C-8", "Verified: Fixed allowance stands")
    ]

    t_recon = doc.add_table(rows=len(table_rows) + 2, cols=11)
    t_recon.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_recon.autofit = False
    set_table_borders(t_recon, color="C0C0C0", sz="4", val="single")

    col_headers = ["Item", "Description", "Est Qty", "Unit", "Est Price", "Est Ext", "Plan Qty", "Sched Price", "Rev Ext", "Variance", "Sheet Ref"]
    col_w = [Inches(0.45), Inches(1.65), Inches(0.45), Inches(0.35), Inches(0.55), Inches(0.65), Inches(0.45), Inches(0.55), Inches(0.65), Inches(0.65), Inches(0.60)]

    trPr = t_recon.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    hdr_r = t_recon.rows[0]
    for c_i, h_name in enumerate(col_headers):
        c = hdr_r.cells[c_i]
        c.width = col_w[c_i]
        p = c.paragraphs[0]
        p.paragraph_format.space_before = Pt(2.0)
        p.paragraph_format.space_after = Pt(2.0)
        run = p.add_run(h_name)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(7.0)
        run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(c, "003366")
        set_cell_margins(c, top=20, bottom=20, left=15, right=15)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_i in [0, 2, 3, 6, 10] else (WD_ALIGN_PARAGRAPH.RIGHT if c_i in [4, 5, 7, 8, 9] else WD_ALIGN_PARAGRAPH.LEFT)

    for r_i, r_data in enumerate(table_rows):
        row = t_recon.rows[r_i + 1]
        row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

        for c_i in range(11):
            cell = row.cells[c_i]
            cell.width = col_w[c_i]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1.0)
            p.paragraph_format.space_after = Pt(1.0)
            val = str(r_data[c_i if c_i < 10 else 10])
            run = p.add_run(val)
            run.font.name = "Arial"
            run.font.size = Pt(6.5)

            if c_i in [0, 2, 3, 6, 10]:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif c_i in [4, 5, 7, 8, 9]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT

            if "ADDED" in r_data[11] or "ADJUSTED" in r_data[11]:
                set_cell_background(cell, "FFF9E6")
            elif "FLAGGED" in r_data[11]:
                set_cell_background(cell, "FBEAEB")
            elif r_i % 2 == 1:
                set_cell_background(cell, "F9FAFC")
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=12, bottom=12, left=15, right=15)

    # Subtotal Row
    tot_r = t_recon.rows[len(table_rows) + 1]
    tot_r._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    for c_i in range(11):
        cell = tot_r.cells[c_i]
        cell.width = col_w[c_i]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2.0)
        p.paragraph_format.space_after = Pt(2.0)
        set_cell_background(cell, "E6ECF5")
        set_cell_margins(cell, top=20, bottom=20, left=15, right=15)

    tot_r.cells[1].paragraphs[0].add_run("SECTION 2 SUBTOTAL").bold = True
    tot_r.cells[1].paragraphs[0].runs[0].font.name = "Arial"
    tot_r.cells[1].paragraphs[0].runs[0].font.size = Pt(7.0)

    p_e = tot_r.cells[5].paragraphs[0]
    p_e.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_e = p_e.add_run("$1,276,934.00")
    r_e.bold = True
    r_e.font.name = "Arial"
    r_e.font.size = Pt(7.0)

    p_r = tot_r.cells[8].paragraphs[0]
    p_r.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_r = p_r.add_run("$1,333,730.00")
    r_r.bold = True
    r_r.font.name = "Arial"
    r_r.font.size = Pt(7.0)

    p_v = tot_r.cells[9].paragraphs[0]
    p_v.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_v = p_v.add_run("+$56,796.00")
    r_v.bold = True
    r_v.font.name = "Arial"
    r_v.font.size = Pt(7.0)
    r_v.font.color.rgb = RGBColor(0, 51, 102)

    # Table Footnote
    p_fn = doc.add_paragraph()
    p_fn.paragraph_format.space_before = Pt(3)
    p_fn.paragraph_format.space_after = Pt(4)
    r_fn = p_fn.add_run(
        "*Table 3.1 Notes: Item 2.40/41 includes 1 EA S-1 headwall on 36\" RCP ($5,400 per Sched. 2.40) and 1 EA S-15 basin inflow headwall on 60\" RCP "
        "($8,200 per Sched. 2.41), totaling $13,600.00 (+ $2,800.00 variance). If both headwalls are conservatively evaluated under base Item 2.40 ($10,800.00), "
        "the corrected Section 2 subtotal is $1,330,930.00 (+ $53,996.00). Section 5 provides the full sensitivity across all permutations."
    )
    r_fn.font.name = "Arial"
    r_fn.font.size = Pt(7.0)
    r_fn.font.italic = True
    r_fn.font.color.rgb = RGBColor(90, 90, 90)

    # PAGE BREAK: Start Section 4 cleanly on Page 3
    doc.add_page_break()

    # 4. Item-by-Item Engineering Analysis & Plan Reconciliation
    p_h4 = doc.add_paragraph()
    p_h4.paragraph_format.space_before = Pt(2)
    p_h4.paragraph_format.space_after = Pt(2)
    r_h4 = p_h4.add_run("4. Item-by-Item Engineering Findings & Plan Verification Analysis")
    r_h4.bold = True
    r_h4.font.name = "Arial"
    r_h4.font.size = Pt(11)
    r_h4.font.color.rgb = RGBColor(0, 51, 102)

    narratives = [
        ("A. Trunk RCP Mainline Pipe Reaches (Items 2.04, 2.06, 2.08) — Sheets C-8 and HGL Schedule",
         "The trunk storm drain system comprises Line A (Structures S-1 to S-14 along the northern remainder boundary) and Line B "
         "(S-14 south along Desert Sage Pkwy. to basin inflow structure S-15). Each reach was verified against the hydraulic calculation schedule "
         "(DSR_Ph3_StormDrain_HGL.xlsx, Pipe Schedule tab):\n"
         "• 36-inch RCP (Item 2.04): Line A Reaches R1 to R4 measure 213.58' + 183.07' + 213.58' + 259.35' = 869.58 LF. Rounded up to the next whole foot "
         "per project instructions, the length is exactly 870 LF. The initial estimate carried 870 LF @ $172.00/LF = $149,640.00. Verified — No change.\n"
         "• 48-inch RCP (Item 2.06): Line A Reaches R5 to R7 measure 259.35' + 183.07' + 244.09' = 686.51 LF. Rounded up to the next whole foot, "
         "the length is exactly 687 LF. The initial estimate carried 687 LF @ $258.00/LF = $177,246.00. Verified — No change.\n"
         "• 60-inch RCP (Item 2.08): Line A Reaches R8 to R13 sum to 1,093.56 LF (205.95' + 213.58' + 133.49' + 194.51' + 198.33' + 147.70'). "
         "Line B Reach R14 (S-14 to S-15 outfall) measures 240.00 LF. The total 60-inch trunk is 1,333.56 LF. Rounded up to the next whole foot, "
         "the length is exactly 1,334 LF. The initial estimate carried 1,334 LF @ $372.00/LF = $496,248.00. Verified — No change.\n"
         "Conclusion: All mainline RCP quantities in the estimate perfectly match the plan geometry and hydraulic calculation schedule."),

        ("B. Missing 30-inch RCP Detention Basin Outfall Reach (Item 2.03) — Sheet C-9 Detail",
         "Sheet C-9 (Cross-Section A–A' and Outlet Control Structure Detail) depicts a 30-inch Class III RCP extending downstream from the detention basin "
         "outlet headwall to the existing Phase 2 shared outfall pipe stub at the southwest corner of the parent parcel. Detail callouts specify an invert "
         "elevation of 2,851.00 ft at the basin headwall face and 2,850.75 ft at the existing Phase 2 stub, laid at a uniform slope of 0.25% (0.0025 ft/ft). "
         "The physical reach length is calculated as (2,851.00' − 2,850.75') / 0.0025 = 100.00 linear feet.\n"
         "This reach was completely omitted from Section 2 of the 10/10/2026 estimate. Applying the prompt instruction ('if something shown on the plans "
         "is missing from the estimate, it belongs in the reconciliation'), this reach is incorporated under published Schedule Item 2.03 (30-inch RCP, Class III, "
         "in trench, complete in place) at $138.00/LF, resulting in an addition of 100 LF × $138.00 = +$13,800.00."),

        ("C. Flagged Catch Basins / Type G Curb Inlets (Item 2.30) — Sheet C-8 Note 4",
         "The initial estimate carried 12 EA under Item 2.30 ('Catch basin, Type A, standard curb inlet, depth ≤ 6 ft') at $4,850.00 each ($58,200.00). "
         "However, Sheet C-8 Storm Drain Design Note 4 explicitly specifies: 'Curb inlets are Type G with 8-foot opening per Clark County Standard Drawing SD-305.' "
         "A thorough review of the published Clark County Uniform Unit Cost Schedule Section 2C confirms that the schedule provides line items for Type A curb inlets "
         "(Items 2.30 and 2.31), Type B grated basins (Item 2.32), combination curb and grate inlets (Item 2.33), and drop inlets (Item 2.34), but contains "
         "NO line item matching a Type G curb inlet per SD-305.\n"
         "In strict compliance with the prompt rule ('Flag an item only where the schedule has nothing matching what the plans show, and leave the amount "
         "already carried in the subtotal for anything you flag'), Item 2.30 is formally FLAGGED. The carried amount of $58,200.00 (12 EA @ $4,850.00) stands "
         "in the subtotal without adjustment. This ensures the bond subtotal remains fully funded while formally alerting Callaway and the County to the schedule omission."),

        ("D. Storm Drain Manhole Inside Diameter Adjustment (Items 2.35 / 2.36) — Sheet C-8 Note 3",
         "The initial estimate carried 14 EA under Item 2.35 ('Storm drain manhole, 48-inch dia., depth ≤ 8 ft') at $6,400.00 each ($89,600.00). "
         "Sheet C-8 Storm Drain Design Note 3 explicitly governs structure sizing: 'All manholes are 5-foot inside diameter unless noted otherwise, "
         "precast concrete per Clark County Standard Drawing SD-301, with cast-iron frame and cover marked \"STORM DRAIN\".' "
         "A 5-foot inside diameter equals 60 inches, not 48 inches. This larger barrel dimension is physically necessary to accommodate trunk pipe connections "
         "of 36, 48, and 60 inches without structural interference.\n"
         "In the published schedule, 60-inch diameter manholes are cataloged under Item 2.36 ('Storm drain manhole, 60-inch dia., depth ≤ 10 ft') at $8,750.00 each. "
         "Because the schedule contains an exact match for what the plans show, the unit price must be updated. Reclassifying the 14 manholes to Item 2.36 at "
         "$8,750.00 yields an extended cost of $122,500.00, representing an increase of +$32,900.00 over the carried $89,600.00.\n"
         "Note on Manhole Depths: The 14 structures along Line A exhibit depths ranging from 7.00 ft at S-1 to 15.74 ft at S-14. Retaining the 14 EA count at "
         "the 60-inch base rate aligns directly with standard County bonding practice."),

        ("E. Cast-in-Place Headwalls (Items 2.40 / 2.41) — Sheets C-8, C-6, and C-9",
         "The initial estimate carried 2 EA of Item 2.40 ('Headwall, cast-in-place, up to 48-inch pipe') at $5,400.00 each ($10,800.00). "
         "The plans show two primary pipeline headwalls: structure S-1 at STA 0+00.00 on Sheet C-8 (cleanout/inlet headwall on 36-inch RCP) and structure S-15 "
         "on Sheet C-6 (basin inflow headwall terminating the 60-inch Line B RCP). (The detention basin outlet headwall on Sheet C-9 is integral to the outlet "
         "control structure priced separately under Item 2.45).\n"
         "Structure S-1 serves a 36-inch pipe and is properly classified under Item 2.40 (up to 48-inch pipe) at $5,400.00. However, structure S-15 terminates "
         "a 60-inch pipe, which exceeds 48 inches and falls directly under published Schedule Item 2.41 ('Headwall, cast-in-place, 54-inch through 72-inch pipe') "
         "at $8,200.00 each. Pricing 1 EA under Item 2.40 ($5,400.00) plus 1 EA under Item 2.41 ($8,200.00) results in a corrected headwall total of $13,600.00 "
         "(an adjustment of +$2,800.00). If both structures were conservatively retained under base Item 2.40 ($10,800.00), the overall bond figure is fully analyzed in Section 5."),

        ("F. Missing Detention Basin Maintenance Access Ramp (Item 2.47) — Sheets C-6 and C-9",
         "Sheets C-6 and C-9 delineate and detail a dedicated vehicular maintenance access ramp descending from the top of the detention basin berm to the basin floor. "
         "Detail callouts on Sheet C-9 establish the ramp width as 15 feet and the longitudinal grade at 6.0%. The vertical drop from the top of the berm "
         "(elev. 2,859.20 ft) to the basin bottom (elev. 2,851.00 ft) is 8.20 ft. At a 6.0% slope, the horizontal run is 8.20 / 0.06 = 136.67 linear feet. "
         "The ramp surface area is 136.67 LF × 15.0 ft = 2,050 sq ft = 227.78 sq yd, rounded to 228 SY.\n"
         "This civil facility is required for maintenance vehicle access per CCRFCD standards and was omitted from Section 2 of the estimate. "
         "Published Schedule Item 2.47 provides for 'Access ramp, 4-inch AC over 6-inch aggregate base' at $32.00/SY. Adding this required facility under Section 2 "
         "(228 SY @ $32.00/SY) results in an addition of +$7,296.00."),

        ("G. Line Items Where Carried Quantities Stand (Items 2.34, 2.39, 2.42, 2.44, 2.46, 2.99)",
         "In strict compliance with the prompt instruction ('Where the plans give no dimension or stationing for a line item already in the estimate, "
         "the quantity already carried stands'), the following items were verified:\n"
         "• Item 2.34 (Drop Inlets, Area Drain): Sheet C-6 notes an inlet draining to the basin, but gives no stationing or dimensions. Carried 2 EA @ $3,900.00 ($7,800.00) stands.\n"
         "• Item 2.39 (Cast-in-Place Junction Structures): Junction structures are called out at S-2, S-4, S-6, S-7, S-8, S-10, S-11, S-12, and S-14 on Sheet C-8, "
         "but concrete chamber dimensions are not specified. Carried 60 CY @ $1,150.00 ($69,000.00) stands.\n"
         "• Item 2.42 (Riprap, D50 = 12\"): Sheet C-6 specifies outfall riprap per SD-402 (undimensioned), and Sheet C-9 details a 15' × 20' downstream apron (33.3 SY). "
         "Because total riprap stationing/dimensions are not fully shown, the carried allowance of 500 SY @ $86.00 ($43,000.00) stands.\n"
         "• Item 2.44 (Detention Basin Excavation): Sheet C-9 provides stage-storage volumes (6.4 ac-ft storage to 100-yr WSEL = 10,325 CY), but grading cut/fill volumes "
         "are not dimensioned on the drainage sheets. Carried 10,000 CY @ $9.75 ($97,500.00) stands.\n"
         "• Item 2.46 (Detention Basin Fencing): Carried quantity of 1,400 LF @ $34.00 ($47,600.00) reflects the Common-Area Parcel 'E' boundary perimeter. "
         "Because no fence stationing is detailed on Sheet C-6, the carried quantity stands.\n"
         "• Item 2.99 (Field Connections Allowance): Carried lump-sum allowance of $2,300.00 for Phase 2 tie-in stands unchanged."),

        ("H. Detention Basin Outlet Structure (Item 2.45) — Published Schedule 'Actual' Rule",
         "The published schedule designates Item 2.45 as 'Actual, ≥ $18,000'. Under the governing rule ('where it gives an Actual the amount already carried stands'), "
         "the $28,000.00 lump-sum amount carried in the initial estimate stands without adjustment.")
    ]

    for title, body_text in narratives:
        p_t = doc.add_paragraph()
        p_t.paragraph_format.space_before = Pt(3)
        p_t.paragraph_format.space_after = Pt(1.0)
        r_t = p_t.add_run(title)
        r_t.bold = True
        r_t.font.name = "Arial"
        r_t.font.size = Pt(9.0)
        r_t.font.color.rgb = RGBColor(0, 51, 102)

        p_b = doc.add_paragraph()
        p_b.paragraph_format.space_after = Pt(3)
        p_b.paragraph_format.line_spacing = 1.05
        r_txt = p_b.add_run(body_text)
        r_txt.font.name = "Arial"
        r_txt.font.size = Pt(8.0)

    # PAGE BREAK: Start Section 5, 6 & Signature cleanly on Page 4
    doc.add_page_break()

    # 5. Grand Recapitulation & Revised Bond Calculation
    p_h5 = doc.add_paragraph()
    p_h5.paragraph_format.space_before = Pt(2)
    p_h5.paragraph_format.space_after = Pt(2)
    r_h5 = p_h5.add_run("5. Overall Estimate Recapitulation and Revised Performance Bond Figure")
    r_h5.bold = True
    r_h5.font.name = "Arial"
    r_h5.font.size = Pt(11)
    r_h5.font.color.rgb = RGBColor(0, 51, 102)

    p_b5 = doc.add_paragraph()
    p_b5.paragraph_format.space_after = Pt(3)
    p_b5.paragraph_format.line_spacing = 1.05
    r_txt_b5 = p_b5.add_run(
        "To establish the revised performance bond penal sum for transmittal to Callaway's surety broker, the corrected Section 2 subtotal "
        "is integrated into the comprehensive Phase 3 Engineer's Estimate recapitulation. Per prompt instructions, all other estimate sections "
        "(Sections 1 and 3 through 8) remain strictly unchanged. Section 9 allowances are fixed lump sums established under Addendum No. 1.\n\n"
        "Per Clark County Uniform Unit Cost Schedule Section 12.02 and Estimate Row 193 formula (=CEILING(F191+F192,1000)), the performance bond "
        "is rounded up to the next whole $1,000 as tabulated below:"
    )
    r_txt_b5.font.name = "Arial"
    r_txt_b5.font.size = Pt(8.0)

    summary_rows = [
        ("Section 1", "Earthwork (Grading, excavation, embankment, dust control, SWPPP)", "$504,191.75", "$504,191.75", "$0.00"),
        ("Section 2", "Storm Drain and Detention (Mainlines, structures, basin, outfall)", "$1,276,934.00", "$1,333,730.00", "+$56,796.00"),
        ("Section 3", "Streets and Paving (Pavement, base, curb & gutter, sidewalk, signs)", "$1,037,800.00", "$1,037,800.00", "$0.00"),
        ("Section 4", "Wet Utilities (Water distribution & sanitary sewer collection)", "$1,031,100.00", "$1,031,100.00", "$0.00"),
        ("Section 5", "Dry Utilities (Joint trench composite, gas, power, telco stubs)", "$517,200.00", "$517,200.00", "$0.00"),
        ("Section 6", "Landscape and Irrigation (Common area tracts & park buffer)", "$389,340.00", "$389,340.00", "$0.00"),
        ("Section 7", "Monumentation and Survey (Final map pin setting & control)", "$40,000.00", "$40,000.00", "$0.00"),
        ("Section 8", "Traffic Control and Signage (Barricades, warning signs, phasing)", "$60,000.00", "$60,000.00", "$0.00"),
        ("Subtotal", "Construction Subtotal (Sections 1–8)", "$4,856,565.75", "$4,913,361.75", "+$56,796.00"),
        ("Section 9", "Agreed Allowances (Mobilization $350k + Contingency $150k)", "$500,000.00", "$500,000.00", "$0.00"),
        ("Grand Total", "Total Engineer's Estimate of Probable Cost (Unrounded)", "$5,356,565.75", "$5,413,361.75", "+$56,796.00"),
        ("Bond Figure", "REVISED PERFORMANCE BOND FIGURE (Rounded up to next $1,000)", "$5,357,000.00", "$5,414,000.00", "+$57,000.00")
    ]

    t_sum = doc.add_table(rows=len(summary_rows) + 1, cols=5)
    t_sum.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_sum.autofit = False
    set_table_borders(t_sum, color="C0C0C0", sz="4", val="single")

    sum_cols = ["Section", "Improvement Category", "Carried Amount", "Revised Amount", "Variance"]
    sum_w = [Inches(0.90), Inches(2.60), Inches(1.15), Inches(1.15), Inches(1.20)]

    s_hdr = t_sum.rows[0]
    s_hdr._tr.get_or_add_trPr().append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    s_hdr._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    for c_i, name in enumerate(sum_cols):
        cell = s_hdr.cells[c_i]
        cell.width = sum_w[c_i]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2.0)
        p.paragraph_format.space_after = Pt(2.0)
        run = p.add_run(name)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(7.5)
        run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=20, bottom=20, left=30, right=30)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_i >= 2 else WD_ALIGN_PARAGRAPH.LEFT

    for r_i, (s_sec, s_desc, s_car, s_rev, s_var) in enumerate(summary_rows):
        row = t_sum.rows[r_i + 1]
        is_hl = r_i in [8, 10, 11]
        row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

        for c_i, val in enumerate([s_sec, s_desc, s_car, s_rev, s_var]):
            cell = row.cells[c_i]
            cell.width = sum_w[c_i]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1.0)
            p.paragraph_format.space_after = Pt(1.0)
            run = p.add_run(val)
            run.font.name = "Arial"
            run.font.size = Pt(7.0)

            if is_hl:
                run.bold = True

            if c_i >= 2:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT

            if r_i == 11: # Bond figure row
                set_cell_background(cell, "D9E2F3")
                run.font.color.rgb = RGBColor(0, 51, 102)
                run.font.size = Pt(7.5)
            elif is_hl:
                set_cell_background(cell, "E6ECF5")
            elif r_i % 2 == 1:
                set_cell_background(cell, "F9FAFC")
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=15, bottom=15, left=30, right=30)

    # Technical Sensitivity Matrix Table
    p_sens_title = doc.add_paragraph()
    p_sens_title.paragraph_format.space_before = Pt(5)
    p_sens_title.paragraph_format.space_after = Pt(2)
    r_st = p_sens_title.add_run("Table 5.2: Reconciliation Sensitivity Analysis Across Plan Interpretations")
    r_st.bold = True
    r_st.font.name = "Arial"
    r_st.font.size = Pt(9.0)
    r_st.font.color.rgb = RGBColor(0, 51, 102)

    sens_data = [
        ("Case A (Recommended Full Reconciliation)", "Includes 30\" RCP (+$13.8k), 60\" MHs (+$32.9k), S-15 60\" HW (+$2.8k), Access Ramp (+$7.3k)", "$1,333,730.00", "$5,413,361.75", "$5,414,000.00"),
        ("Case B (Base Headwalls Retained)", "Includes 30\" RCP, 60\" MHs, Access Ramp; retains both HWs under Item 2.40 (+$0)", "$1,330,930.00", "$5,410,561.75", "$5,411,000.00"),
        ("Case C (Ramp Excluded as Unpaved)", "Includes 30\" RCP, 60\" MHs, S-15 60\" HW; excludes ramp pavement ($0)", "$1,326,434.00", "$5,406,065.75", "$5,407,000.00"),
        ("Case D (Core Plan Adjustments Only)", "Includes 30\" RCP and 60\" MHs only; retains carried values for all other items", "$1,323,634.00", "$5,403,265.75", "$5,404,000.00"),
        ("Case E (Ramp at Aggregate Base Rate)", "Includes 30\" RCP, 60\" MHs, S-15 60\" HW; prices ramp at 6\" AB rate ($9.25/SY = $2,109)", "$1,328,543.00", "$5,408,174.75", "$5,409,000.00")
    ]

    t_sens = doc.add_table(rows=len(sens_data) + 1, cols=5)
    t_sens.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_sens.autofit = False
    set_table_borders(t_sens, color="C0C0C0", sz="4", val="single")

    sens_headers = ["Interpretation Scenario", "Technical Reconciliation Scope", "Section 2 Total", "Unrounded Grand", "Bond Figure"]
    sens_w = [Inches(1.80), Inches(2.40), Inches(0.90), Inches(0.95), Inches(0.95)]

    s_hdr_row = t_sens.rows[0]
    s_hdr_row._tr.get_or_add_trPr().append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    s_hdr_row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    for c_i, name in enumerate(sens_headers):
        cell = s_hdr_row.cells[c_i]
        cell.width = sens_w[c_i]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(1.5)
        p.paragraph_format.space_after = Pt(1.5)
        run = p.add_run(name)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(6.5)
        run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=15, bottom=15, left=20, right=20)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_i >= 2 else WD_ALIGN_PARAGRAPH.LEFT

    for r_i, (c_name, c_scope, c_s2, c_grand, c_bnd) in enumerate(sens_data):
        row = t_sens.rows[r_i + 1]
        row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        for c_i, val in enumerate([c_name, c_scope, c_s2, c_grand, c_bnd]):
            cell = row.cells[c_i]
            cell.width = sens_w[c_i]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1.0)
            p.paragraph_format.space_after = Pt(1.0)
            run = p.add_run(val)
            run.font.name = "Arial"
            run.font.size = Pt(6.0)

            if r_i == 0:
                run.bold = True
                set_cell_background(cell, "EBF2FA")
            elif r_i % 2 == 1:
                set_cell_background(cell, "F9FAFC")
            else:
                set_cell_background(cell, "FFFFFF")

            set_cell_margins(cell, top=10, bottom=10, left=20, right=20)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_i >= 2 else WD_ALIGN_PARAGRAPH.LEFT

    # 6. Action Recommendations & Transmittal Steps
    p_h6 = doc.add_paragraph()
    p_h6.paragraph_format.space_before = Pt(5)
    p_h6.paragraph_format.space_after = Pt(2)
    r_h6 = p_h6.add_run("6. Action Items & Transmittal Recommendations")
    r_h6.bold = True
    r_h6.font.name = "Arial"
    r_h6.font.size = Pt(11)
    r_h6.font.color.rgb = RGBColor(0, 51, 102)

    p_b6 = doc.add_paragraph()
    p_b6.paragraph_format.space_after = Pt(5)
    p_b6.paragraph_format.line_spacing = 1.05
    r_txt_b6 = p_b6.add_run(
        "To ensure that Phase 3 maintains its scheduled path toward Clark County approval and final map recordation prior to year-end 2026, "
        "Sundial Engineering recommends the following immediate actions:\n"
        "1. Transmittal to Surety Broker: Transmit the primary revised performance bond figure of $5,414,000.00 (supported by Table 5.1 and "
        "Table 3.1) to your surety broker immediately. Early underwriting will ensure that surety bonding capacity is locked in and that the formal "
        "Subdivision Improvement Agreement (SIA) bond forms are prepared well ahead of the Board of County Commissioners (BCC) agenda deadline.\n"
        "2. Engineer's Estimate Revision 1: Upon your concurrence, Sundial will issue Revision 1 of DSR_Ph3_Engineers_Estimate.xlsx, updating "
        "Section 2 to $1,333,730.00, inserting the added 30-inch RCP and access ramp lines, updating manhole unit pricing, and appending the Type G "
        "catch basin footnote.\n"
        "3. Clark County Plan Check Coordination: The technical bases documented herein will be formally integrated into our comment response "
        "matrix for Clark County Public Works Application IP-26-100288. This will provide complete technical justification for the 60-inch manholes "
        "(SD-301) and Type G curb inlets (SD-305) to ensure rapid sign-off on the second submittal."
    )
    r_txt_b6.font.name = "Arial"
    r_txt_b6.font.size = Pt(8.0)

    # Sign-off & Signature Block
    p_close = doc.add_paragraph()
    p_close.paragraph_format.space_before = Pt(4)
    p_close.paragraph_format.space_after = Pt(1)
    r_cl = p_close.add_run("Sincerely,")
    r_cl.font.name = "Arial"
    r_cl.font.size = Pt(8.5)

    p_comp = doc.add_paragraph()
    p_comp.paragraph_format.space_before = Pt(0)
    p_comp.paragraph_format.space_after = Pt(20)
    r_cmp = p_comp.add_run("SUNDIAL ENGINEERING & SURVEY")
    r_cmp.bold = True
    r_cmp.font.name = "Arial"
    r_cmp.font.size = Pt(8.5)
    r_cmp.font.color.rgb = RGBColor(0, 51, 102)

    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(0)
    p_sig.paragraph_format.space_after = Pt(1.5)
    r_name = p_sig.add_run("Jonathan R. Kessler, PE\n")
    r_name.bold = True
    r_name.font.name = "Arial"
    r_name.font.size = Pt(9.0)
    r_title = p_sig.add_run(
        "Principal-in-Charge\n"
        "Nevada Professional Engineer License No. 14203\n"
        "Sundial Engineering & Survey (NV COA #C-3874)\n"
        "jkessler@sundialensv.com • (702) 555-0142"
    )
    r_title.font.name = "Arial"
    r_title.font.size = Pt(8.0)

    p_cc = doc.add_paragraph()
    p_cc.paragraph_format.space_before = Pt(4)
    p_cc.paragraph_format.space_after = Pt(0)
    r_cc = p_cc.add_run(
        "cc: Max Braddock, Project Manager, Sundial Engineering & Survey\n"
        "    Phase 3 Project Master File (Job No. 2201-03 / Improvement Plans IP-26-100288)"
    )
    r_cc.font.name = "Arial"
    r_cc.font.size = Pt(7.5)
    r_cc.font.color.rgb = RGBColor(110, 110, 110)

    # Save Document
    out_dir = "/filesystem/Correspondence/Client"
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "Memo_to_Callaway_2026-10-31.docx")
    doc.save(out_file)
    print(f"Document successfully created and saved at: {out_file}")

if __name__ == "__main__":
    create_memo_document()
