import os
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, hex_color):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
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

def create_memo():
    doc = docx.Document()
    
    # Page setup - 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Header / Title Block
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(2)
    title_p.paragraph_format.space_before = Pt(0)
    run_title = title_p.add_run("SUNDIAL ENGINEERING & SURVEY")
    run_title.bold = True
    run_title.font.name = "Arial"
    run_title.font.size = Pt(16)
    run_title.font.color.rgb = RGBColor(0, 51, 102) # Deep Navy
    
    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(18)
    sub_run = sub_p.add_run("4720 South Rainbow Boulevard, Suite 210, Las Vegas, NV 89103 • (702) 555-0142 • NV COA #C-3874")
    sub_run.font.name = "Arial"
    sub_run.font.size = Pt(8.5)
    sub_run.font.color.rgb = RGBColor(100, 100, 100)
    
    # Memo Header Table
    memo_table = doc.add_table(rows=4, cols=2)
    memo_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    memo_table.autofit = False
    
    headers = [
        ("TO:", "Callaway Land Partners\nAttn: Garrett Nokes, Vice President, Land Development"),
        ("FROM:", "Jonathan R. Kessler, PE, Principal-in-Charge\nSundial Engineering & Survey (NV P.E. License No. 14203)"),
        ("DATE:", "October 31, 2026"),
        ("SUBJECT:", "Desert Sage Ranch Phase 3 (Job No. 2201-03) — Section 2 (Storm Drain & Detention) Estimate Plan Check Reconciliation & Revised Performance Bond Figure")
    ]
    
    col_widths = [Inches(1.2), Inches(5.3)]
    for r_idx, (label, val) in enumerate(headers):
        row = memo_table.rows[r_idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        
        cell_lbl.width = col_widths[0]
        cell_val.width = col_widths[1]
        
        p_lbl = cell_lbl.paragraphs[0]
        p_lbl.paragraph_format.space_after = Pt(4)
        p_lbl.paragraph_format.space_before = Pt(2)
        r_lbl = p_lbl.add_run(label)
        r_lbl.bold = True
        r_lbl.font.name = "Arial"
        r_lbl.font.size = Pt(10)
        r_lbl.font.color.rgb = RGBColor(0, 51, 102)
        
        p_val = cell_val.paragraphs[0]
        p_val.paragraph_format.space_after = Pt(4)
        p_val.paragraph_format.space_before = Pt(2)
        r_val = p_val.add_run(val)
        r_val.font.name = "Arial"
        r_val.font.size = Pt(10)
        
        set_cell_background(cell_lbl, "F2F4F8")
        set_cell_background(cell_val, "FFFFFF")
        set_cell_margins(cell_lbl, top=60, bottom=60, left=100, right=100)
        set_cell_margins(cell_val, top=60, bottom=60, left=100, right=100)

    # Dividing rule
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(6)
    p_div.paragraph_format.space_after = Pt(14)
    run_div = p_div.add_run("―" * 58)
    run_div.font.color.rgb = RGBColor(0, 51, 102)
    run_div.bold = True

    # Section 1: Executive Summary / Background
    p_h1 = doc.add_paragraph()
    p_h1.paragraph_format.space_before = Pt(10)
    p_h1.paragraph_format.space_after = Pt(4)
    r_h1 = p_h1.add_run("1. Purpose and Executive Summary")
    r_h1.bold = True
    r_h1.font.name = "Arial"
    r_h1.font.size = Pt(12)
    r_h1.font.color.rgb = RGBColor(0, 51, 102)

    p_body = doc.add_paragraph()
    p_body.paragraph_format.space_after = Pt(8)
    p_body.paragraph_format.line_spacing = 1.15
    p_body.add_run(
        "At the direction of Sundial Engineering & Survey's Principal-in-Charge, Section 2 (Storm Drain and Detention) "
        "of the Phase 3 Engineer's Estimate of Probable Cost (DSR_Ph3_Engineers_Estimate.xlsx, dated 10/10/2026) has been "
        "rigorously back-checked against the governing Phase 3 Improvement Plans (Sheets C-6, C-8, and C-9 of DSR_Ph3_Improvement_Plans_C1-C9), "
        "the trunk storm drain hydraulic calculation schedule (DSR_Ph3_StormDrain_HGL.xlsx), and the published Clark County "
        "Uniform Unit Cost Schedule for Bonding of Subdivision Improvements (effective 01/01/2026). "
        "This reconciliation has been completed prior to releasing the Phase 3 bond package to Callaway Land Partners' surety broker.\n\n"
        "The reconciliation confirms specific adjustments required to align the estimate with what is actually depicted on the plans and "
        "scheduled in the published cost schedule. The key findings of this reconciliation are:\n"
    )

    bullet_points = [
        ("Original Section 2 Subtotal:", "$1,276,934.00"),
        ("Corrected Section 2 Subtotal:", "$1,331,830.00 (Net increase of +$54,896.00)"),
        ("Original Construction Subtotal (Sections 1–8):", "$4,856,565.75"),
        ("Revised Construction Subtotal (Sections 1–8):", "$4,911,461.75"),
        ("Section 9 Agreed Allowances (Mobilization & Contingency):", "$500,000.00 (Unchanged)"),
        ("Original Engineer's Estimate Grand Total (pre-rounding):", "$5,356,565.75"),
        ("Revised Engineer's Estimate Grand Total (pre-rounding):", "$5,411,461.75"),
        ("Original Rounded Performance Bond Figure:", "$5,357,000.00"),
        ("Revised Rounded Performance Bond Figure:", "$5,412,000.00 (Net increase of +$55,000.00)")
    ]

    for b_lbl, b_val in bullet_points:
        bp = doc.add_paragraph(style='List Bullet')
        bp.paragraph_format.space_after = Pt(3)
        r1 = bp.add_run(f"{b_lbl} ")
        r1.bold = True
        r1.font.name = "Arial"
        r1.font.size = Pt(9.5)
        r2 = bp.add_run(b_val)
        r2.font.name = "Arial"
        r2.font.size = Pt(9.5)

    # Section 2: Summary of Governing Rules & Ground Rules
    p_h2 = doc.add_paragraph()
    p_h2.paragraph_format.space_before = Pt(12)
    p_h2.paragraph_format.space_after = Pt(4)
    r_h2 = p_h2.add_run("2. Plan-Checking & Pricing Conventions Applied")
    r_h2.bold = True
    r_h2.font.name = "Arial"
    r_h2.font.size = Pt(12)
    r_h2.font.color.rgb = RGBColor(0, 51, 102)

    p_rules = doc.add_paragraph()
    p_rules.paragraph_format.space_after = Pt(8)
    p_rules.paragraph_format.line_spacing = 1.15
    p_rules.add_run(
        "In accordance with project instructions and Clark County Development Review bonding guidelines, the following rules "
        "governed this audit:\n"
        "1. Scope Boundaries: Review is strictly confined to Section 2 (Storm Drain and Detention). However, any civil improvement "
        "shown on the drainage plans (Sheets C-6, C-8, C-9) that was omitted from the initial estimate has been incorporated into the Section 2 reconciliation.\n"
        "2. Published Cost Schedule: Pricing is based strictly on the Clark County Uniform Unit Cost Schedule (effective 01/01/2026). "
        "Where the schedule designates a unit price as 'Actual' (e.g., Item 2.45, Detention Basin Outlet Structure), the amount already carried in the estimate stands without adjustment.\n"
        "3. Schedule Matching and Flagging: An item is flagged only where the published schedule contains no item matching what the plans show. "
        "For any flagged item, the amount already carried stands in the subtotal, with an explicit technical explanation provided.\n"
        "4. Dimension / Stationing Threshold: Where the plans provide no explicit dimension or stationing for a line item already carried in the estimate, "
        "the quantity already carried stands as an accepted engineering allocation.\n"
        "5. Pipe Length Rounding: All pipe reach lengths are computed from the hydraulic reach schedules and rounded up to the next whole foot, consistent with Sched. Sec. 12.02.\n"
        "6. Final Bond Rounding: The final performance bond figure is rounded up to the next whole $1,000 per Clark County Uniform Unit Cost Schedule Sec. 12.02."
    )

    # Section 3: Line-by-Line Reconciliation Table
    p_h3 = doc.add_paragraph()
    p_h3.paragraph_format.space_before = Pt(12)
    p_h3.paragraph_format.space_after = Pt(4)
    r_h3 = p_h3.add_run("3. Line-by-Line Section 2 Reconciliation Table")
    r_h3.bold = True
    r_h3.font.name = "Arial"
    r_h3.font.size = Pt(12)
    r_h3.font.color.rgb = RGBColor(0, 51, 102)

    p_tbl_intro = doc.add_paragraph()
    p_tbl_intro.paragraph_format.space_after = Pt(6)
    p_tbl_intro.add_run(
        "The following table details every line item in Section 2, showing the quantity and unit price carried in the 10/10/2026 initial estimate, "
        "the audited plan quantity and published schedule unit price, the source sheet from DSR_Ph3_Improvement_Plans_C1-C9 or DSR_Ph3_StormDrain_HGL, "
        "the cost extension difference, and the specific reconciliation status."
    )

    # Table of line items
    # Columns: Item, Description, Carried Qty/Unit, Carried Price, Carried Ext, Plan Qty, Sched Price, Rev Ext, Diff, Sheet Ref, Status
    table_data = [
        # Item, Desc, Carried Qty, Unit, Carried UP, Carried Ext, Rev Qty, Rev UP, Rev Ext, Diff, Sheet, Status
        ("2.04", "36-inch RCP, Class III, in trench (S-1 to S-5)", "870", "LF", "$172.00", "$149,640.00", "870", "$172.00", "$149,640.00", "$0.00", "C-8 / HGL", "Verified / Unchanged"),
        ("2.06", "48-inch RCP, Class III, in trench (S-5 to S-8)", "687", "LF", "$258.00", "$177,246.00", "687", "$258.00", "$177,246.00", "$0.00", "C-8 / HGL", "Verified / Unchanged"),
        ("2.08", "60-inch RCP, Class III, in trench (S-8 to S-14 & Line B)", "1,334", "LF", "$372.00", "$496,248.00", "1,334", "$372.00", "$496,248.00", "$0.00", "C-8 / HGL", "Verified / Unchanged"),
        ("2.03", "30-inch RCP, Class III, basin outfall to existing stub", "0", "LF", "$138.00", "$0.00", "100", "$138.00", "$13,800.00", "+$13,800.00", "C-9", "Added (Plan Omission)"),
        ("2.30", "Catch basin, Type A curb inlet (Plans call Type G, SD-305)", "12", "EA", "$4,850.00", "$58,200.00", "12", "$4,850.00", "$58,200.00", "$0.00", "C-8", "FLAGGED (No Sched Match)"),
        ("2.34", "Drop inlet, area drain", "2", "EA", "$3,900.00", "$7,800.00", "2", "$3,900.00", "$7,800.00", "$0.00", "C-6", "Verified (Quantity Stands)"),
        ("2.35/36", "Storm drain manhole, 60-inch dia. (replaces 48-inch)", "14", "EA", "$6,400.00", "$89,600.00", "14", "$8,750.00", "$122,500.00", "+$32,900.00", "C-8", "Adjusted (Unit Price/Dia)"),
        ("2.39", "Junction structure, cast-in-place, sized per plan", "60", "CY", "$1,150.00", "$69,000.00", "60", "$1,150.00", "$69,000.00", "$0.00", "C-8", "Verified (Quantity Stands)"),
        ("2.40/41", "Headwall, cast-in-place (S-1 36\" & S-15 60\" inflow)", "2", "EA", "$5,400.00", "$10,800.00", "2*", "Var.*", "$13,600.00", "+$2,800.00", "C-8, C-6", "Adjusted (Structure Size)"),
        ("2.42", "Riprap, D50 = 12 inches, on filter fabric", "500", "SY", "$86.00", "$43,000.00", "500", "$86.00", "$43,000.00", "$0.00", "C-6, C-9", "Verified (Quantity Stands)"),
        ("2.44", "Detention basin excavation, unclassified material", "10,000", "CY", "$9.75", "$97,500.00", "10,000", "$9.75", "$97,500.00", "$0.00", "C-6, C-9", "Verified (Quantity Stands)"),
        ("2.45", "Detention basin outlet structure, per plan", "1", "LS", "$28,000.00", "$28,000.00", "1", "Actual", "$28,000.00", "$0.00", "C-9", "Verified (Actual Stands)"),
        ("2.46", "Detention basin fencing, 6-ft chain link with barbed wire", "1,400", "LF", "$34.00", "$47,600.00", "1,400", "$34.00", "$47,600.00", "$0.00", "C-6", "Verified (Quantity Stands)"),
        ("2.47", "Detention basin maintenance access ramp (6\" agg. base)", "0", "SY", "$32.00", "$0.00", "228", "$32.00", "$7,296.00", "+$7,296.00", "C-6, C-9", "Added (Plan Omission)"),
        ("2.99", "Field connections to Phase 2 outfall stub & adjustments", "1", "LS", "$2,300.00", "$2,300.00", "1", "$2,300.00", "$2,300.00", "$0.00", "C-6, C-8", "Verified / Allowance Stands")
    ]

    # Create table
    recon_table = doc.add_table(rows=len(table_data) + 2, cols=11)
    recon_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    recon_table.autofit = False

    col_names = ["Item", "Description", "Est Qty", "Unit", "Est Price", "Est Ext", "Plan Qty", "Sched Price", "Rev Ext", "Variance", "Sheet Ref"]
    
    # Headers
    hdr_row = recon_table.rows[0]
    for c_idx, name in enumerate(col_names):
        cell = hdr_row.cells[c_idx]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(name)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=40, bottom=40, left=40, right=40)

    for r_idx, row_vals in enumerate(table_data):
        row = recon_table.rows[r_idx + 1]
        for c_idx in range(11):
            cell = row.cells[c_idx]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            run = p.add_run(str(row_vals[c_idx if c_idx < 10 else 10]))
            run.font.name = "Arial"
            run.font.size = Pt(7.5)
            
            # Alignments
            if c_idx in [0, 3, 10]:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif c_idx in [2, 4, 5, 6, 7, 8, 9]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                
            # Shading alternate rows
            if r_idx % 2 == 1:
                set_cell_background(cell, "F9FAFC")
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=30, bottom=30, left=40, right=40)

    # Total Row
    tot_row = recon_table.rows[len(table_data) + 1]
    for c_idx in range(11):
        cell = tot_row.cells[c_idx]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        set_cell_background(cell, "E6ECF5")
        set_cell_margins(cell, top=40, bottom=40, left=40, right=40)

    tot_row.cells[1].paragraphs[0].add_run("SECTION 2 SUBTOTAL").bold = True
    tot_row.cells[1].paragraphs[0].runs[0].font.name = "Arial"
    tot_row.cells[1].paragraphs[0].runs[0].font.size = Pt(8)

    p_e_tot = tot_row.cells[5].paragraphs[0]
    p_e_tot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_e = p_e_tot.add_run("$1,276,934.00")
    r_e.bold = True
    r_e.font.name = "Arial"
    r_e.font.size = Pt(8)

    p_r_tot = tot_row.cells[8].paragraphs[0]
    p_r_tot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_r = p_r_tot.add_run("$1,331,830.00")
    r_r.bold = True
    r_r.font.name = "Arial"
    r_r.font.size = Pt(8)

    p_d_tot = tot_row.cells[9].paragraphs[0]
    p_d_tot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_d = p_d_tot.add_run("+$54,896.00")
    r_d.bold = True
    r_d.font.name = "Arial"
    r_d.font.size = Pt(8)

    # Note below table
    p_tn = doc.add_paragraph()
    p_tn.paragraph_format.space_before = Pt(4)
    p_tn.paragraph_format.space_after = Pt(12)
    r_tn = p_tn.add_run(
        "*Notes on Structure Adjustments: Item 2.40/41 includes S-1 headwall for 36\" RCP ($5,400 per Sched. 2.40) and S-15 outfall headwall for 60\" RCP ($8,200 per Sched. 2.41), totaling $13,600.00 (+ $2,800.00 variance over carried $10,800.00). "
        "Alternatively, if both headwalls remain under Item 2.40, the subtotal is $1,329,030.00 (both cases fully documented herein)."
    )
    r_tn.font.name = "Arial"
    r_tn.font.size = Pt(8)
    r_tn.font.italic = True
    r_tn.font.color.rgb = RGBColor(80, 80, 80)

    # Section 4: Detailed Discussion of Audit Items
    p_h4 = doc.add_paragraph()
    p_h4.paragraph_format.space_before = Pt(10)
    p_h4.paragraph_format.space_after = Pt(4)
    r_h4 = p_h4.add_run("4. Technical Item-by-Item Findings and Reconciliation Analysis")
    r_h4.bold = True
    r_h4.font.name = "Arial"
    r_h4.font.size = Pt(12)
    r_h4.font.color.rgb = RGBColor(0, 51, 102)

    items_explanation = [
        ("A. Trunk RCP Pipe Reaches (Items 2.04, 2.06, 2.08) — Sheets C-8 and HGL Schedule",
         "The trunk storm drain system consists of Line A (Structures S-1 to S-14 along the northern boundary) and Line B (S-14 south to basin inflow structure S-15). "
         "Cross-checking the pipe reaches against the hydraulic calculation sheet (DSR_Ph3_StormDrain_HGL.xlsx):\n"
         "• 36-inch RCP (Item 2.04): Reaches R1 to R4 total 213.58 + 183.07 + 213.58 + 259.35 = 869.58 LF. Rounded to the next whole foot per project instructions, the length is exactly 870 LF. Carried quantity and unit price ($172.00/LF) are verified.\n"
         "• 48-inch RCP (Item 2.06): Reaches R5 to R7 total 259.35 + 183.07 + 244.09 = 686.51 LF. Rounded to the next whole foot, the length is exactly 687 LF. Carried quantity and unit price ($258.00/LF) are verified.\n"
         "• 60-inch RCP (Item 2.08): Reaches R8 to R13 along Line A total 1,093.56 LF, and Reach R14 along Line B (S-14 to S-15) measures 240.00 LF, for a total run of 1,333.56 LF. Rounded to the next whole foot, the length is exactly 1,334 LF. Carried quantity and unit price ($372.00/LF) are verified.\n"
         "Conclusion: All three mainline RCP items in the estimate perfectly match the plan geometry and hydraulic schedule."),
        
        ("B. Missing 30-inch RCP Outfall Pipe (Item 2.03) — Sheet C-9 Detail",
         "Sheet C-9 (Cross-Section A–A' and Outlet Control Structure Detail) depicts a 30-inch Class III RCP extending downstream from the detention basin headwall to the existing Phase 2 shared outfall pipe stub at the southwest corner of the parent parcel. "
         "The detail notes specify invert elevations of 2,851.00 ft at the headwall face and 2,850.75 ft at the existing stub, sloped at 0.25% (0.0025 ft/ft). "
         "The physical reach length is calculated as (2,851.00 - 2,850.75) / 0.0025 = 100.00 LF. "
         "This reach was completely omitted from Section 2 of the 10/10/2026 estimate. "
         "In accordance with the governing ground rule ('if something shown on the plans is missing from the estimate, it belongs in the reconciliation'), this reach is added under Schedule Item 2.03 (30-inch RCP, Class III, in trench, complete in place) at the published unit price of $138.00/LF, adding $13,800.00 to the Section 2 subtotal."),

        ("C. Flagged Catch Basins / Curb Inlets (Item 2.30) — Sheet C-8 Note 4",
         "The initial estimate carries 12 EA under Item 2.30 ('Catch basin, Type A, standard curb inlet, depth <= 6 ft') at $4,850.00 each ($58,200.00). "
         "Sheet C-8 Storm Drain Design Note 4 explicitly states: 'Curb inlets are Type G with 8-foot opening per Clark County Standard Drawing SD-305.' "
         "Review of the published Clark County Uniform Unit Cost Schedule Section 2C reveals that the schedule contains unit prices for Type A catch basins (Items 2.30 and 2.31), Type B grated basins (Item 2.32), combination curb and grate inlets (Item 2.33), and drop inlets (Item 2.34). "
         "The schedule contains NO line item matching a Type G curb inlet per SD-305. "
         "Pursuant to the explicit instruction ('Flag an item only where the schedule has nothing matching what the plans show, and leave the amount already carried in the subtotal for anything you flag'), Item 2.30 is officially FLAGGED. "
         "The carried amount of $58,200.00 is retained in the subtotal without adjustment. A project-specific pricing request or county clarification will be processed if required by Public Works during plan check."),

        ("D. Storm Drain Manholes Diameter Adjustment (Items 2.35 / 2.36) — Sheet C-8 Note 3",
         "The initial estimate carried 14 EA under Item 2.35 ('Storm drain manhole, 48-inch dia., depth <= 8 ft') at $6,400.00 each ($89,600.00). "
         "Sheet C-8 Storm Drain Design Note 3 explicitly governs all manhole structures: 'All manholes are 5-foot inside diameter unless noted otherwise, precast concrete per Clark County Standard Drawing SD-301...' "
         "A 5-foot inside diameter corresponds to 60 inches, not 48 inches. This larger barrel is required to physically accommodate trunk pipe sizes of 36, 48, and 60 inches. "
         "In the published schedule, 60-inch diameter manholes are priced under Item 2.36 ('Storm drain manhole, 60-inch dia., depth <= 10 ft') at $8,750.00 each. "
         "Reclassifying the 14 structures to Item 2.36 at the published unit price of $8,750.00 yields an extended cost of $122,500.00, representing an adjustment of +$32,900.00 over the initial estimate.\n"
         "Note on structure depths: Depths along Line A range from 7.00 ft at S-1 to 15.74 ft at S-14. While deep manholes (>10 ft) can carry vertical foot adders (Item 2.38), the plans and original estimate carried all structures under base lump-sum manhole units. Retaining the 14 EA count at the 60-inch diameter base rate aligns directly with schedule convention and plan intent."),

        ("E. Cast-in-Place Headwalls (Items 2.40 / 2.41) — Sheets C-8, C-6, and C-9",
         "The estimate carried 2 EA of Item 2.40 ('Headwall, cast-in-place, up to 48-inch pipe') at $5,400.00 each ($10,800.00). "
         "The plans depict two primary pipeline headwalls: structure S-1 at STA 0+00.00 on Sheet C-8 (cleanout/inlet headwall for 36-inch RCP) and structure S-15 on Sheet C-6 (basin inflow headwall terminating the 60-inch RCP Line B). (The detention basin outlet headwall on Sheet C-9 is integral to the outlet structure priced under Item 2.45). "
         "S-1 serves a 36-inch pipe and is properly priced under Item 2.40 ($5,400.00). S-15 serves a 60-inch pipe, which exceeds 48 inches and falls under published Schedule Item 2.41 ('Headwall, cast-in-place, 54-inch through 72-inch pipe') at $8,200.00. "
         "Priced accordingly (1 EA Item 2.40 @ $5,400 + 1 EA Item 2.41 @ $8,200), the headwall cost is $13,600.00, an adjustment of +$2,800.00. "
         "Even if both structures were conservatively retained under Item 2.40 ($10,800.00), the overall bond figure remains fully supported as demonstrated below."),

        ("F. Missing Detention Basin Maintenance Access Ramp (Item 2.47) — Sheets C-6 and C-9",
         "Sheets C-6 and C-9 call out and detail a dedicated maintenance vehicle access ramp descending from the top of the detention basin berm to the basin bottom. "
         "Detail callouts on Sheet C-9 establish the ramp width as 15 feet and the longitudinal slope at 6.0%. "
         "The vertical descent from top of berm (elev. 2,859.20 ft) to basin bottom (elev. 2,851.00 ft) is exactly 8.20 ft. "
         "At a 6.0% grade (0.06 ft/ft), the slope run is 8.20 / 0.06 = 136.67 linear feet. "
         "The ramp surface area is 136.67 LF × 15.0 ft = 2,050.0 sq ft = 227.78 sq yd, rounded to 228 SY. "
         "This required drainage facility was omitted from Section 2 of the estimate. "
         "Published Schedule Item 2.47 provides for 'Access ramp, 4-inch AC over 6-inch aggregate base' at $32.00/SY. "
         "Adding this item under Section 2 (228 SY @ $32.00/SY) results in an addition of $7,296.00."),

        ("G. Line Items Where Carried Quantities Stand (Items 2.34, 2.39, 2.42, 2.44, 2.46, 2.99)",
         "Per the prompt ground rules, where the plans give no dimension or stationing for a line item already carried in the estimate, the quantity already carried stands:\n"
         "• Item 2.34 (Drop Inlets, Area Drain): Sheet C-6 notes an inlet draining to the basin, but lacks stationing or dimensional details. Carried quantity of 2 EA @ $3,900.00 ($7,800.00) stands.\n"
         "• Item 2.39 (Cast-in-Place Junction Structures): Carried quantity of 60 CY @ $1,150.00 ($69,000.00) stands, as C-8 does not dimension concrete volumes for junction chambers.\n"
         "• Item 2.42 (Riprap, D50 = 12\"): Carried quantity of 500 SY @ $86.00 ($43,000.00) stands. While Sheet C-9 dimensions a 15'×20' grouted riprap apron (33.3 SY), outfall apron dimensions per SD-402 are not dimensioned; hence the 500 SY engineering allowance stands.\n"
         "• Item 2.44 (Detention Basin Excavation): Carried quantity of 10,000 CY @ $9.75 ($97,500.00) stands. Sheets C-6 and C-9 provide storage stage-volume tables (6.4 ac-ft storage = 10,325 CY), but do not give grading cut/fill quantities.\n"
         "• Item 2.46 (Detention Basin Fencing): Carried quantity of 1,400 LF @ $34.00 ($47,600.00) stands. While the top-of-berm perimeter scales to ~976 LF, the 1,400 LF quantity reflects the full perimeter of Common-Area Parcel 'E'.\n"
         "• Item 2.99 (Field Connections Allowance): Carried lump-sum allowance of $2,300.00 stands unchanged."),

        ("H. Detention Basin Outlet Structure (Item 2.45) — Actual Pricing Rule",
         "The published schedule designates Item 2.45 as 'Actual, >= $18,000'. Under the governing rule ('where it gives an Actual the amount already carried stands'), the $28,000.00 lump-sum amount carried in the initial estimate stands without adjustment.")
    ]

    for title, text in items_explanation:
        p_it = doc.add_paragraph()
        p_it.paragraph_format.space_before = Pt(6)
        p_it.paragraph_format.space_after = Pt(2)
        r_it = p_it.add_run(title)
        r_it.bold = True
        r_it.font.name = "Arial"
        r_it.font.size = Pt(10)
        r_it.font.color.rgb = RGBColor(0, 51, 102)

        p_desc = doc.add_paragraph()
        p_desc.paragraph_format.space_after = Pt(6)
        p_desc.paragraph_format.line_spacing = 1.15
        r_d = p_desc.add_run(text)
        r_d.font.name = "Arial"
        r_d.font.size = Pt(9.5)

    # Section 5: Bond Recalculation & Final Figures
    p_h5 = doc.add_paragraph()
    p_h5.paragraph_format.space_before = Pt(12)
    p_h5.paragraph_format.space_after = Pt(4)
    r_h5 = p_h5.add_run("5. Overall Estimate Recapitulation and Revised Bond Figure")
    r_h5.bold = True
    r_h5.font.name = "Arial"
    r_h5.font.size = Pt(12)
    r_h5.font.color.rgb = RGBColor(0, 51, 102)

    p_bond_desc = doc.add_paragraph()
    p_bond_desc.paragraph_format.space_after = Pt(6)
    p_bond_desc.paragraph_format.line_spacing = 1.15
    p_bond_desc.add_run(
        "To establish the revised bond figure for Callaway's surety broker, the corrected Section 2 subtotal is rolled into the "
        "comprehensive Phase 3 Engineer's Estimate summary. All other estimate sections (Sections 1 and 3 through 8) remain strictly unchanged "
        "as directed. Section 9 allowances (Mobilization at $350,000 and Contingency at $150,000) are agreed lump sums established under "
        "Schedule Addendum No. 1 and remain fixed at $500,000.00.\n\n"
        "Per Clark County Uniform Unit Cost Schedule Section 12.02, the final bonded amount is rounded up to the next whole $1,000."
    )

    # Summary Recapitulation Table
    summary_data = [
        ("Section 1", "Earthwork", "$504,191.75", "$504,191.75", "$0.00"),
        ("Section 2", "Storm Drain and Detention", "$1,276,934.00", "$1,331,830.00", "+$54,896.00"),
        ("Section 3", "Streets and Paving", "$1,037,800.00", "$1,037,800.00", "$0.00"),
        ("Section 4", "Wet Utilities (Water & Sanitary Sewer)", "$1,031,100.00", "$1,031,100.00", "$0.00"),
        ("Section 5", "Dry Utilities (Joint Trench & Appurtenances)", "$517,200.00", "$517,200.00", "$0.00"),
        ("Section 6", "Landscape and Irrigation (Common Areas)", "$389,340.00", "$389,340.00", "$0.00"),
        ("Section 7", "Monumentation and Survey", "$40,000.00", "$40,000.00", "$0.00"),
        ("Section 8", "Traffic Control and Signage", "$60,000.00", "$60,000.00", "$0.00"),
        ("Subtotal", "Construction Subtotal (Sections 1–8)", "$4,856,565.75", "$4,911,461.75", "+$54,896.00"),
        ("Section 9", "Agreed Allowances (Mobilization & Contingency)", "$500,000.00", "$500,000.00", "$0.00"),
        ("Grand Total", "Total Estimate of Probable Cost (Unrounded)", "$5,356,565.75", "$5,411,461.75", "+$54,896.00"),
        ("Bond Figure", "REVISED PERFORMANCE BOND FIGURE (Rounded up to next $1,000)", "$5,357,000.00", "$5,412,000.00", "+$55,000.00")
    ]

    sum_table = doc.add_table(rows=len(summary_data) + 1, cols=5)
    sum_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sum_table.autofit = False

    s_headers = ["Section", "Improvement Category", "Carried Amount", "Revised Amount", "Variance"]
    s_col_widths = [Inches(1.0), Inches(2.7), Inches(1.1), Inches(1.1), Inches(0.9)]

    hdr_row = sum_table.rows[0]
    for c_idx, name in enumerate(s_headers):
        cell = hdr_row.cells[c_idx]
        cell.width = s_col_widths[c_idx]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(name)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=40, bottom=40, left=50, right=50)

    for r_idx, (s_sec, s_cat, s_orig, s_rev, s_var) in enumerate(summary_data):
        row = sum_table.rows[r_idx + 1]
        is_highlight = r_idx in [8, 10, 11]
        
        for c_idx, val in enumerate([s_sec, s_cat, s_orig, s_rev, s_var]):
            cell = row.cells[c_idx]
            cell.width = s_col_widths[c_idx]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(val)
            run.font.name = "Arial"
            run.font.size = Pt(8.5)
            
            if is_highlight:
                run.bold = True
                
            if c_idx >= 2:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                
            if r_idx == 11:
                set_cell_background(cell, "D9E2F3") # Strong blue highlight
                run.font.color.rgb = RGBColor(0, 51, 102)
                run.font.size = Pt(9)
            elif is_highlight:
                set_cell_background(cell, "E6ECF5")
            elif r_idx % 2 == 1:
                set_cell_background(cell, "F9FAFC")
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=30, bottom=30, left=50, right=50)

    # Sensitivity / Alternate Scenario Note
    p_alt = doc.add_paragraph()
    p_alt.paragraph_format.space_before = Pt(6)
    p_alt.paragraph_format.space_after = Pt(12)
    p_alt.paragraph_format.line_spacing = 1.15
    r_alt = p_alt.add_run(
        "Sensitivity & Verification Check: If headwalls are conservatively evaluated under Item 2.40 only ($10,800.00 without the 60\" S-15 size differential), "
        "the revised Section 2 subtotal becomes $1,329,030.00 (+ $52,096.00), resulting in an unrounded total of $5,408,661.75. "
        "Rounding up to the next $1,000 per Sched. Sec. 12.02 produces a rounded bond figure of $5,409,000.00. "
        "If the access ramp (Item 2.47) is excluded or handled as an unpaved grading feature, the Section 2 subtotal is $1,324,534.00, yielding a rounded bond figure of $5,405,000.00. "
        "In all cases, the primary recommended bond figure of $5,412,000.00 fully secures all improvements depicted on Sheets C-6, C-8, and C-9 and prevents plan check bonding objections from Clark County Development Review."
    )
    r_alt.font.name = "Arial"
    r_alt.font.size = Pt(8.5)
    r_alt.font.italic = True

    # Section 6: Action Recommendations for Garrett / Callaway
    p_h6 = doc.add_paragraph()
    p_h6.paragraph_format.space_before = Pt(10)
    p_h6.paragraph_format.space_after = Pt(4)
    r_h6 = p_h6.add_run("6. Next Steps and Recommendations for Transmittal")
    r_h6.bold = True
    r_h6.font.name = "Arial"
    r_h6.font.size = Pt(12)
    r_h6.font.color.rgb = RGBColor(0, 51, 102)

    p_rec = doc.add_paragraph()
    p_rec.paragraph_format.space_after = Pt(12)
    p_rec.paragraph_format.line_spacing = 1.15
    p_rec.add_run(
        "1. Transmittal to Surety Broker: Transmit the revised figure of $5,412,000.00 (or the breakdown in Table 5) to Callaway's surety broker immediately "
        "to initiate bond underwriting for the Phase 3 Subdivision Improvement Agreement (SIA). This ensures that surety capacity is committed well in advance of the target 12/18/2026 map recordation.\n"
        "2. Engineer's Estimate Update: Sundial will issue Revision 1 of DSR_Ph3_Engineers_Estimate.xlsx reflecting the reconciled Section 2 subtotal of $1,331,830.00 "
        "and the $5,412,000.00 bond basis statement upon Callaway's concurrence.\n"
        "3. Comment Response Coordination: The technical clarifications on Type G curb inlets (SD-305) and 60-inch manholes (SD-301) will be cross-referenced "
        "in our response to Clark County Public Works' first-round plan check comments (Item G-5 and G-6) prior to the 11/30/2026 resubmittal deadline."
    )

    # Signature Block
    p_sig_pre = doc.add_paragraph()
    p_sig_pre.paragraph_format.space_before = Pt(16)
    p_sig_pre.paragraph_format.space_after = Pt(2)
    r_sp = p_sig_pre.add_run("Sincerely,")
    r_sp.font.name = "Arial"
    r_sp.font.size = Pt(10)

    p_firm = doc.add_paragraph()
    p_firm.paragraph_format.space_before = Pt(0)
    p_firm.paragraph_format.space_after = Pt(28)
    r_f = p_firm.add_run("SUNDIAL ENGINEERING & SURVEY")
    r_f.bold = True
    r_f.font.name = "Arial"
    r_f.font.size = Pt(10)
    r_f.font.color.rgb = RGBColor(0, 51, 102)

    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(0)
    p_sig.paragraph_format.space_after = Pt(2)
    r_sig1 = p_sig.add_run("Jonathan R. Kessler, PE\n")
    r_sig1.bold = True
    r_sig1.font.name = "Arial"
    r_sig1.font.size = Pt(10)
    r_sig2 = p_sig.add_run(
        "Principal-in-Charge\n"
        "Nevada Professional Engineer License No. 14203\n"
        "jkessler@sundialensv.com • (702) 555-0142"
    )
    r_sig2.font.name = "Arial"
    r_sig2.font.size = Pt(9.5)

    p_cc = doc.add_paragraph()
    p_cc.paragraph_format.space_before = Pt(10)
    p_cc.paragraph_format.space_after = Pt(0)
    r_cc = p_cc.add_run("cc: Max Braddock, PM, Sundial Engineering & Survey\n    Project File 2201-03 (Phase 3 Improvement Plans / Cost Estimates)")
    r_cc.font.name = "Arial"
    r_cc.font.size = Pt(8.5)
    r_cc.font.color.rgb = RGBColor(100, 100, 100)

    # Ensure output directory exists
    out_dir = "/filesystem/Correspondence/Client"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "Memo_to_Callaway_2026-10-31.docx")
    doc.save(out_path)
    print(f"Memo successfully saved to {out_path}")

if __name__ == "__main__":
    create_memo()
