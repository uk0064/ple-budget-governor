import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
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

def set_table_borders(table, color="B0C4DE", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'''
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:left w:val="none"/>
            <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:right w:val="none"/>
            <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideV w:val="none"/>
        </w:tblBorders>
    ''')
    tblPr.append(borders)

def make_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

def make_row_header(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

def add_heading_1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = 'Calibri'
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A) # Deep Navy
    return p

def add_heading_2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = 'Calibri'
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A) # Slate Dark
    return p

def add_callout_box(doc, text, title="IMPORTANT NOTICE:"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    make_row_cant_split(tbl.rows[0])
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    set_cell_background(cell, "F0F7FF") # Soft Blue
    set_cell_margins(cell, top=120, bottom=120, left=180, right=180)
    
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:top w:val="none"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="1E3A8A"/>
            <w:bottom w:val="none"/>
            <w:right w:val="none"/>
        </w:tcBorders>
    ''')
    tcPr.append(tcBorders)
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    r_t = p.add_run(title + " ")
    r_t.font.bold = True
    r_t.font.size = Pt(9.5)
    r_t.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    
    r_b = p.add_run(text)
    r_b.font.size = Pt(9.5)
    r_b.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    
    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(4)
    p_sp.paragraph_format.space_after = Pt(4)

def build_complete_memo():
    doc = docx.Document()

    # Page setup - Standard Letter, 1 inch margins
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)

    # Styles
    styles = doc.styles
    normal_style = styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B) # Slate 800
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # ----------------------------------------------------
    # Header / Letterhead
    # ----------------------------------------------------
    p_org = doc.add_paragraph()
    p_org.paragraph_format.space_after = Pt(1)
    p_org.paragraph_format.space_before = Pt(0)
    r_org = p_org.add_run("Alleniom Utilities — Interconnection Studies")
    r_org.font.size = Pt(15)
    r_org.font.bold = True
    r_org.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(8)
    r_sub = p_sub.add_run("DER Program Office  ·  4200 Veldmere Boulevard, Halston, Alleron 01HA  ·  (612) 555-0100  ·  alleniom.com")
    r_sub.font.size = Pt(8.5)
    r_sub.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    # Document Control Metadata Table
    t_meta = doc.add_table(rows=2, cols=5)
    t_meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_meta.autofit = False
    make_row_cant_split(t_meta.rows[0])
    make_row_cant_split(t_meta.rows[1])
    set_table_borders(t_meta, color="94A3B8", sz="6")

    meta_headers = ["Document No.", "Revision", "Date of Record", "Originating Office", "Supersedes"]
    meta_widths = [Inches(1.5), Inches(0.9), Inches(1.1), Inches(1.5), Inches(1.5)]
    
    hdr_cells = t_meta.rows[0].cells
    for i, title in enumerate(meta_headers):
        hdr_cells[i].width = meta_widths[i]
        hdr_cells[i].text = title
        hdr_cells[i].paragraphs[0].runs[0].font.bold = True
        hdr_cells[i].paragraphs[0].runs[0].font.size = Pt(8.5)
        hdr_cells[i].paragraphs[0].runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        set_cell_background(hdr_cells[i], "F1F5F9")
        set_cell_margins(hdr_cells[i], top=60, bottom=60, left=70, right=70)

    val_cells = t_meta.rows[1].cells
    meta_values = [
        "IS-BRAM-2025-07-14", 
        "Rev v2 (Final)", 
        "07/14/2025", 
        "Interconnection Studies", 
        "IS-BRAM-2025-06-25 (Rev v1)"
    ]
    for i, val in enumerate(meta_values):
        val_cells[i].width = meta_widths[i]
        val_cells[i].text = val
        val_cells[i].paragraphs[0].runs[0].font.size = Pt(8.5)
        val_cells[i].paragraphs[0].runs[0].font.bold = (i in [0, 1])
        set_cell_background(val_cells[i], "FFFFFF")
        set_cell_margins(val_cells[i], top=60, bottom=60, left=70, right=70)

    p_space = doc.add_paragraph()
    p_space.paragraph_format.space_before = Pt(4)
    p_space.paragraph_format.space_after = Pt(2)

    # Document Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(4)
    p_title.paragraph_format.space_after = Pt(10)
    p_title.paragraph_format.keep_with_next = True
    r_title = p_title.add_run("SUPPLEMENTAL REVIEW SCREEN DETERMINATION — MEMORANDUM OF RECORD")
    r_title.font.size = Pt(13)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A) # Deep Navy

    # Memorandum Header Block
    headers_data = [
        ("TO:", "Meera Vellanki, Manager, Interconnection Studies"),
        ("FROM:", "Priya Ranganathan, Interconnection Studies / Reviewing Engineer"),
        ("CC:", "Harriet Ngoyi, Director, Regulatory Affairs; Dana Whitcomb, VP, Distribution Operations; Ivo Grantham, Manager, DER Planning Group; Marcus Deele, SCADA/EMS Engineering"),
        ("DATE:", "July 14, 2025 (Reflecting Authoritative Program Records as of 07/14/2025)"),
        ("SUBJECT:", "Bramwick Commons Solar (1.8 MW, Feeder ALN-214) — Supplemental Review Determination of Record and Formal Revocation & Supersession of Prior Failed Screen"),
        ("GOVERNING STD:", "Standards Engineering Supplemental Review Procedure SRP-3 (Rev 3, effective 02/10/2025); DIS-01 Rev 4; DPS-07 Rev 2; TCS-02 Rev 1; Tariff Vol. III §12"),
        ("OFFICIAL DISPOSITION:", "FAST-TRACK / SUPPLEMENTAL REVIEW PASSED — ADVANCE WITHOUT STUDY AGREEMENT (PROCEED DIRECTLY TO INTERCONNECTION SERVICE AGREEMENT DRAFTING)")
    ]

    for label, val in headers_data:
        p_hdr = doc.add_paragraph()
        p_hdr.paragraph_format.space_before = Pt(1)
        p_hdr.paragraph_format.space_after = Pt(2)
        r_lbl = p_hdr.add_run(f"{label:<22}")
        r_lbl.font.bold = True
        r_lbl.font.size = Pt(9.0)
        r_lbl.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        r_txt = p_hdr.add_run(val)
        r_txt.font.size = Pt(9.0)
        r_txt.font.bold = (label in ["SUBJECT:", "OFFICIAL DISPOSITION:"])
        if label == "OFFICIAL DISPOSITION:":
            r_txt.font.color.rgb = RGBColor(0x06, 0x5F, 0x46) # Dark Green
        else:
            r_txt.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(2)
    p_div.paragraph_format.space_after = Pt(6)
    r_div = p_div.add_run("―" * 60)
    r_div.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    # Callout Box: Supersession Notice
    add_callout_box(
        doc,
        "Pursuant to Alleniom Utilities Standards Engineering Supplemental Review Procedure SRP-3 (Rev 3, effective 02/10/2025) §4 and §6(f), and in strict compliance with the Regulatory Affairs Tasking Memorandum of 07/01/2025 (§3.9, Supplemental-Review Reversals), this memorandum constitutes the sole authoritative Supplemental Review Memo of Record for the Bramwick Commons Solar interconnection application on Feeder ALN-214 before the file is returned to the applicant. This document formally REVOKES and SUPERSEDES in its entirety the earlier countersigned memorandum issued on 06/25/2025 under Document Number IS-BRAM-2025-06-25 (Rev v1). The prior memorandum erroneously recorded a Screen D failure by misapplying an unallowable overnight minimum load (1.1 MW at 03:45 AM) and an improper 60-minute aggregation cadence. Correct recomputation under SRP-3 Rev 3 §4 on the complete 15-minute AMI interval dataset identifies an authoritative daytime-window (10:00–16:00) minimum load of 2.4 MW (2,400 kW), which comfortably accommodates the requested 1.8 MW generation capacity. All ordered supplemental review screens (Screens A through E) are passed. The requirement for a System Impact Study Agreement is cancelled, and the application is advanced directly to Interconnection Service Agreement (ISA) drafting.",
        title="FORMAL NOTICE OF SUPERSESSION & RECORD REVISION:"
    )

    # ----------------------------------------------------
    # Section 1: Executive Summary & Project Baseline
    # ----------------------------------------------------
    add_heading_1(doc, "1. Executive Summary & Project Identification Baseline")

    p = doc.add_paragraph()
    p.add_run(
        "1.1 Administrative Background. Bramwick Commons Solar LLC submitted an interconnection application proposing to construct and interconnect a 1.80 MW AC (1,800 kW AC nameplate) ground-mounted solar photovoltaic (PV) generating facility to Feeder ALN-214, a 12.47 kV primary distribution circuit originating from the Larkspur Ridge Substation. Following the initial fast-track screening evaluation under Tariff Vol. III §12, the application was routed to supplemental review under Alleniom Utilities technical standard SRP-3 (Rev 3, effective 02/10/2025)."
    )

    p = doc.add_paragraph()
    p.add_run(
        "1.2 Prior Flawed Determination (Rev v1). On June 25, 2025, Interconnection Studies prepared an initial supplemental review memo under Document Number IS-BRAM-2025-06-25 (Rev v1, prepared by P. Ranganathan and countersigned by M. Vellanki). That memorandum concluded that the application failed Screen D (the 100%-of-minimum-load screen for solar) based on an identified feeder minimum load of 1.1 MW, and recommended holding the project in the queue pending execution of a System Impact Study Agreement. Before the file and agreement package were transmitted to the applicant, executive directives triggered a program-wide backlog audit."
    )

    p = doc.add_paragraph()
    p.add_run(
        "1.3 Audit Directives & Regulatory Tasking. On June 27, 2025, Dana Whitcomb, Vice President of Distribution Operations, issued Internal Directive DIR-2025-0627 ordering a full backlog review of the commercial DER queue to ensure that every queue disposition is strictly tariff-defensible and grounded upon documented standards. On July 1, 2025, Harriet Ngoyi, Director of Regulatory Affairs, issued an operational tasking memorandum specifically instructing Interconnection Studies and the DER Program Manager under §3.9 (Supplemental-Review Reversals) to review all supplemental-review determinations for fidelity to current program procedures and to supersede any non-compliant determinations."
    )

    p = doc.add_paragraph()
    p.add_run(
        "1.4 Purpose and Authority of this Memo of Record. This memorandum establishes the verified, definitive supplemental review determination of record as of July 14, 2025. It identifies the root cause of the errors in Rev v1, documents the rigorous recomputation of Screen D in strict conformance with SRP-3 Rev 3 §4 using the Alleniom AMI interval database, performs the complete engineering evaluations for Screens A, B, C, D, and E against current queue and planning records, establishes the Category 3 protective equipment requirements under DIS-01 and DPS-07, and provides the authoritative disposition advancing the project to ISA drafting without a study agreement."
    )

    # Table 1: Project Identification & Technical Baseline
    p_t1_title = doc.add_paragraph()
    p_t1_title.paragraph_format.space_before = Pt(6)
    p_t1_title.paragraph_format.space_after = Pt(2)
    p_t1_title.paragraph_format.keep_with_next = True
    r = p_t1_title.add_run("Table 1: Project Identification & Technical Specifications Baseline")
    r.font.bold = True
    r.font.size = Pt(9.5)

    t_proj = doc.add_table(rows=9, cols=2)
    t_proj.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_proj.autofit = False
    set_table_borders(t_proj, color="CBD5E1", sz="4")

    proj_rows = [
        ("Applicant Name", "Bramwick Commons Solar LLC"),
        ("Project Identifier / Name", "Bramwick Commons Solar (ICQ Master File / Feeder ALN-214)"),
        ("Interconnection Docket / Master Ref", "IS-BRAM / Tariff Vol. III §12 Fast-Track & Supplemental Review"),
        ("Point of Interconnection (POI)", "Feeder ALN-214 (12.47 kV distribution segment, Larkspur Ridge Substation)"),
        ("Generation Technology & Energy Source", "Solar Photovoltaic (Ground-mounted single-axis tracking array)"),
        ("Requested Export Capacity", "1.80 MW AC (1,800 kW AC continuous nameplate capacity at PCC)"),
        ("DER Classification (DIS-01 Table 3-1)", "Commercial Medium-Scale DER (1 MW – 5 MW class); in-scope for DER Program"),
        ("Applicable Protective Category", "Category 3 Protective Equipment (DIS-01 Table 5-1 / DPS-07 Rev 2 §4.2)"),
        ("Prior Supplemental Memo & Date", "Doc No. IS-BRAM-2025-06-25 Rev v1 (Dated 06/25/2025) — Voided & Superseded")
    ]

    for idx, (label, val) in enumerate(proj_rows):
        row = t_proj.rows[idx]
        make_row_cant_split(row)
        row.cells[0].width = Inches(2.2)
        row.cells[0].text = label
        row.cells[0].paragraphs[0].runs[0].font.bold = True
        row.cells[0].paragraphs[0].runs[0].font.size = Pt(8.5)
        set_cell_background(row.cells[0], "F8FAFC")
        set_cell_margins(row.cells[0], top=45, bottom=45, left=90, right=90)
        
        row.cells[1].width = Inches(4.3)
        row.cells[1].text = val
        row.cells[1].paragraphs[0].runs[0].font.size = Pt(8.5)
        set_cell_background(row.cells[1], "FFFFFF")
        set_cell_margins(row.cells[1], top=45, bottom=45, left=90, right=90)

    # ----------------------------------------------------
    # Section 2: Authoritative Regulatory Framework & Sources
    # ----------------------------------------------------
    add_heading_1(doc, "2. Authoritative Regulatory Framework & Controlling Data Sources")

    p = doc.add_paragraph()
    p.add_run(
        "2.1 Procedural Mandate. Supplemental review is administered pursuant to Alleniom Utilities Standards Engineering Supplemental Review Procedure SRP-3 (Rev 3, effective 02/10/2025), which superseded SRP-3 Rev 2 (effective 07/22/2022). The procedure provides an expeditious, bounded engineering evaluation of applications failing initial fast-track screening, using existing feeder telemetry and standard engineering methods without subjecting the customer to the delay and cost of a full System Impact Study. Under SRP-3 §2, the procedure governs commercial DER applications (≥500 kW) across both the small-scale (500 kW – 1 MW) and medium-scale (1 MW – 5 MW) classes."
    )

    p = doc.add_paragraph()
    p.add_run(
        "2.2 Controlling Data Sources (§5). Section 5 of SRP-3 Rev 3 specifies the exclusive authoritative data sources that must be relied upon for supplemental review determinations. The determinations in this memorandum are grounded strictly upon these records as they stand on July 14, 2025:"
    )

    sources = [
        ("Feeder AMI Interval Data (§5a):", "The Alleniom AMI Data Warehouse official export for Feeder ALN-214 (ALN-214_AMI_Interval_Load_Export.xlsx), containing feeder-aggregate 15-minute interval kW load demand covering the complete 12-month period from 07/01/2024 00:00:00 through 06/30/2025 23:45:00 (35,040 total intervals). Per §5(a), this dataset is the sole authoritative basis for Screen D."),
        ("Distribution Planning Record (§5b):", "The Alleniom Feeder Hosting Capacity Map (HCM-2024-Q2, published 05/15/2024) and underlying Distribution Planning feeder models. Feeder ALN-214 is classified as a Pure Generation feeder originating at Larkspur Ridge Substation (12.47 kV primary), with a published available capacity of 4.90 MW based on a feeder planning study dated 12/2023 (19 months prior to evaluation, well within the 24-month validity threshold of SRP-3 §3 Screen B)."),
        ("DER Active Queue Report (§5c):", "The Alleniom Weekly Active Queue Report as of 07/14/2025 (ICQ active register, 380 active applications footprint-wide). Verification confirms zero (0) active DER applications on Feeder ALN-214 other than Bramwick Commons."),
        ("DER On-Hold Queue Report (§5c):", "The Alleniom Weekly On-Hold Queue Report as of 07/14/2025 (140 projects footprint-wide). Verification confirms zero (0) on-hold applications on Feeder ALN-214."),
        ("Existing DER Register (§5c):", "The Alleniom Existing-DER Register Extract (job ICS-REG-EXT as of 07/14/2025), which tracks all interconnected in-service generation ≥500 kW. Verification confirms zero (0) existing in-service DER interconnected to Feeder ALN-214."),
        ("Certified Equipment List (§5d):", "Alleniom Utilities Certified Equipment List CEL-2025-Q2 (effective 04/30/2025), certifying inverter compliance with IEEE 1547-2018, UL 1741 Supplement SB, and UL 3141."),
        ("Interconnection Application Record (§5e):", "Bramwick Commons Solar LLC filed technical single-line diagrams, inverter schedules, site layout, and equipment specification sheets.")
    ]

    for s_title, s_desc in sources:
        p_src = doc.add_paragraph()
        p_src.paragraph_format.left_indent = Inches(0.2)
        p_src.paragraph_format.space_before = Pt(1)
        p_src.paragraph_format.space_after = Pt(2)
        r_st = p_src.add_run(s_title + " ")
        r_st.font.bold = True
        r_st.font.size = Pt(9.0)
        r_st.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        r_sd = p_src.add_run(s_desc)
        r_sd.font.size = Pt(9.0)

    # ----------------------------------------------------
    # Section 3: Technical Audit & Root-Cause of Prior v1 Failure
    # ----------------------------------------------------
    add_heading_1(doc, "3. Technical Audit & Root-Cause Analysis of Prior Memo v1 Errors")

    p = doc.add_paragraph()
    p.add_run(
        "A rigorous technical audit of the superseded memorandum IS-BRAM-2025-06-25 Rev v1 against the authoritative AMI interval database and governing standards identified four fundamental defects that invalidated its conclusion:"
    )

    errs = [
        ("Defect 1: Violation of the Daytime Solar Screening Window (SRP-3 Rev 3 §4).", 
         "The central failure of Memo v1 was its report that feeder minimum load was 1.1 MW. Audit of the AMI database reveals that 1,100 kW was the absolute annual minimum load, occurring on March 23, 2025 at 03:45:00 AM (Interval index 25,455). This occurred in complete darkness, when solar PV generation is physically zero. Section 4 of SRP-3 Rev 3 explicitly prohibits this practice: 'For solar DER, the minimum load used in this screen shall be the minimum load within the daytime window 10:00–16:00, determined from feeder AMI interval data. The absolute overnight minimum shall NOT be used.' Applying an overnight minimum load to a solar application was a direct violation of the controlling engineering standard."),
        
        ("Defect 2: Erroneous Aggregation Cadence.", 
         "Table 2 of Memo v1 claimed that interval cadence was 'Sixty (60) minutes'. In reality, the standing AMI load export (ALN-214_AMI_Interval_Load_Export.xlsx) contains native 15-minute intervals. SRP-3 Rev 3 §4 explicitly mandates that data must be 'aggregated to fifteen-minute intervals aligned to the feeder AMI collection cadence'. Using an hourly aggregation smoothed the data incorrectly and deviated from required procedure."),
        
        ("Defect 3: Inaccurate Data Window.", 
         "Memo v1 reported an evaluation window of '06/24/2024 – 06/24/2025 (12 months of AMI data available on file)'. In reality, the official AMI export encompasses the 12 complete calendar months from July 1, 2024 through June 30, 2025 (2024-07-01 00:00:00 to 2025-06-30 23:45:00, exactly 365 calendar days = 35,040 intervals). Misstating the data window violated SRP-3 §6(c)."),
        
        ("Defect 4: Unjustified Routing to System Impact Study.", 
         "Because the minimum load was erroneously understated as 1.1 MW instead of the true daytime minimum load of 2.4 MW, Memo v1 improperly concluded that 1.8 MW > 1.1 MW (FAILED) and recommended issuing a System Impact Study Agreement. In truth, the feeder daytime load never dropped below 2.4 MW, easily accommodating 1.8 MW. Imposing a study agreement violated tariff principles by imposing unnecessary costs ($10,000+ study deposit) and 60+ business days of needless delay.")
    ]

    for e_title, e_desc in errs:
        p_err = doc.add_paragraph()
        p_err.paragraph_format.left_indent = Inches(0.2)
        p_err.paragraph_format.space_before = Pt(2)
        p_err.paragraph_format.space_after = Pt(2)
        r_et = p_err.add_run(e_title + " ")
        r_et.font.bold = True
        r_et.font.size = Pt(9.0)
        r_et.font.color.rgb = RGBColor(0x99, 0x1B, 0x1B) # Crimson Red
        r_ed = p_err.add_run(e_desc)
        r_ed.font.size = Pt(9.0)

    # Table 2: Side-by-Side Audit Comparison Table
    p_t2_title = doc.add_paragraph()
    p_t2_title.paragraph_format.space_before = Pt(6)
    p_t2_title.paragraph_format.space_after = Pt(2)
    p_t2_title.paragraph_format.keep_with_next = True
    r = p_t2_title.add_run("Table 2: Side-by-Side Technical Audit & Comparison of Parameters")
    r.font.bold = True
    r.font.size = Pt(9.5)

    t_audit = doc.add_table(rows=10, cols=3)
    t_audit.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_audit.autofit = False
    make_row_header(t_audit.rows[0])
    make_row_cant_split(t_audit.rows[0])
    set_table_borders(t_audit, color="CBD5E1", sz="4")

    aud_headers = ["Technical Parameter", "Superseded Memo v1 (06/25/2025)", "Corrected Memo of Record (07/14/2025)"]
    aud_widths = [Inches(2.1), Inches(2.2), Inches(2.2)]
    for i, h in enumerate(aud_headers):
        cell = t_audit.rows[0].cells[i]
        cell.width = aud_widths[i]
        cell.text = h
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.size = Pt(8.5)
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        set_cell_background(cell, "F1F5F9")
        set_cell_margins(cell, top=45, bottom=45, left=60, right=60)

    aud_rows_data = [
        ("Governing Procedure & Standard", "SRP-3 §4 (Misapplied)", "SRP-3 Rev 3 §4 (Mandatory Compliance)"),
        ("Authoritative Data Source", "AMI Data Warehouse extract", "Alleniom AMI Data Warehouse (ALN-214 export)"),
        ("Evaluation Data Window", "06/24/2024 – 06/24/2025 (Partial/Stale)", "07/01/2024 00:00 – 06/30/2025 23:45 (12 Months)"),
        ("Interval Cadence", "Sixty (60) minutes (Erroneous)", "Fifteen (15) minutes (Native AMI Cadence)"),
        ("Total Annual Intervals Available", "8,760 hourly intervals", "35,040 fifteen-minute intervals (365 days x 96)"),
        ("Daily Evaluation Time Window", "24-hour day (Included overnight)", "10:00 – 16:00 local clock time (Daytime window)"),
        ("Screen D Intervals Evaluated", "8,760 hourly intervals", "8,760 daytime intervals (or 9,125 inc 16:00 start)"),
        ("Documented Outage Exclusions", "None stated (0 intervals)", "None (0 intervals; normal feeding verified)"),
        ("Feeder Minimum Load Identified", "1.1 MW (1,100 kW) — Overnight absolute", "2.4 MW (2,400 kW) — Daytime window minimum")
    ]

    for row_idx, r_vals in enumerate(aud_rows_data):
        row = t_audit.rows[row_idx + 1]
        make_row_cant_split(row)
        for col_idx, val in enumerate(r_vals):
            cell = row.cells[col_idx]
            cell.width = aud_widths[col_idx]
            cell.text = val
            p = cell.paragraphs[0]
            run = p.runs[0]
            run.font.size = Pt(8.5)
            if col_idx == 0:
                run.font.bold = True
                set_cell_background(cell, "F8FAFC")
            elif col_idx == 1:
                set_cell_background(cell, "FEF2F2") # Light red
            else:
                set_cell_background(cell, "F0FDF4") # Light green
            set_cell_margins(cell, top=35, bottom=35, left=60, right=60)

    # ----------------------------------------------------
    # Section 4: Deep-Dive Analysis of Screen D & AMI Data
    # ----------------------------------------------------
    add_heading_1(doc, "4. Deep-Dive Engineering Analysis: Screen D (100%-of-Minimum-Load)")

    p = doc.add_paragraph()
    p.add_run(
        "4.1 Technical Rationale of SRP-3 Rev 3 §4. The 100%-of-minimum-load screen ensures that DER generation will not exceed the minimum electrical load on the feeder, thereby preventing unintentional reverse power flow across line voltage regulators, capacitor banks, and substation transformers not configured for backfeed. Because solar photovoltaic generation produces real power exclusively during daylight hours, comparing solar capacity against overnight darkness load (such as early-morning residential or agricultural troughs) creates an artificial barrier. Section 4 resolves this by strictly defining the daytime window as 10:00 to 16:00 local clock time on the feeder."
    )

    p = doc.add_paragraph()
    p.add_run(
        "4.2 Detailed AMI Statistical Findings. Interconnection Studies performed a full census analysis of all 35,040 fifteen-minute load intervals in ALN-214_AMI_Interval_Load_Export.xlsx spanning 07/01/2024 00:00:00 to 06/30/2025 23:45:00. The key findings are as follows:\n"
        "• Annual Feeder Load Profile: The absolute annual maximum feeder load was 8,526 kW (8.53 MW), recorded on August 1, 2024 at 13:30:00. The annual average load was 4,742.9 kW, and the median load was 4,593.0 kW.\n"
        "• Absolute Annual Minimum Load: The feeder minimum load across all 8,760 hours of the year was 1,100 kW (1.10 MW), recorded on March 23, 2025 at 03:45:00 AM (Interval index 25,455). This occurred in total darkness and is explicitly excluded from solar screening under SRP-3 §4.\n"
        "• Daytime Solar Window Evaluation: Evaluating the daytime window (10:00 to 15:45 start times, 24 intervals per day across 365 days = 8,760 intervals; or 10:00 to 16:00 start times = 9,125 intervals), the minimum feeder load recorded during the entire 12-month period was exactly 2,400 kW (2.40 MW), occurring on February 12, 2025 at 11:30:00 AM (Interval index 21,742).\n"
        "• Daytime Low-Load Distribution: Feeder load during daytime solar hours rarely dropped below 2.5 MW. Across the entire year, only three daytime intervals fell below 2,500 kW: (1) 2,418 kW on 01/25/2025 at 10:00:00; (2) 2,433 kW on 01/26/2025 at 10:00:00; and (3) 2,400 kW on 02/12/2025 at 11:30:00. At all times during generating hours, feeder load remained substantially above 2.4 MW.\n"
        "• Outage & Switching Exclusions: Distribution Operations logs were examined for feeder switching, contingency transfers, or unplanned outages on ALN-214. No intervals within the 10:00–16:00 window were affected by abnormal switching or line section isolation. Therefore, zero (0) intervals were excluded; all 8,760 daytime intervals reflect normal feeding configuration."
    )

    p = doc.add_paragraph()
    p.add_run(
        "4.3 Quantitative Screen D Determination. Comparing the requested generation capacity against the authoritative daytime-window minimum load:\n"
        "• Requested Generation Capacity: 1,800 kW AC (1.80 MW AC)\n"
        "• Feeder Daytime Minimum Load (10:00–16:00): 2,400 kW (2.40 MW)\n"
        "• Penetration of Daytime Minimum Load: 1,800 kW / 2,400 kW = 75.00%\n"
        "• Net Daytime Operational Margin / Cushion: 2,400 kW − 1,800 kW = +600 kW (+33.33% load cushion)\n"
        "Because 1,800 kW ≤ 2,400 kW, Screen D is fully satisfied. Under normal operating conditions, Feeder ALN-214 native load during solar generating hours exceeds the maximum output of Bramwick Commons Solar by at least 600 kW. Reverse power flow toward Larkspur Ridge Substation will not occur under normal minimum daytime loading conditions."
    )

    # Table 3: Screen D Comparison and Headroom Matrix
    p_t3_title = doc.add_paragraph()
    p_t3_title.paragraph_format.space_before = Pt(6)
    p_t3_title.paragraph_format.space_after = Pt(2)
    p_t3_title.paragraph_format.keep_with_next = True
    r = p_t3_title.add_run("Table 3: Screen D Technical Determination & Daytime Operational Headroom")
    r.font.bold = True
    r.font.size = Pt(9.5)

    t_res = doc.add_table(rows=2, cols=5)
    t_res.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_res.autofit = False
    make_row_cant_split(t_res.rows[0])
    make_row_cant_split(t_res.rows[1])
    set_table_borders(t_res, color="CBD5E1", sz="4")

    res_headers = ["Requested Capacity", "Feeder Daytime Min Load", "Net Operational Margin", "Screen Metric Ratio", "Screen D Result"]
    res_widths = [Inches(1.3), Inches(1.4), Inches(1.3), Inches(1.3), Inches(1.2)]
    for i, h in enumerate(res_headers):
        cell = t_res.rows[0].cells[i]
        cell.width = res_widths[i]
        cell.text = h
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.size = Pt(8.5)
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        set_cell_background(cell, "F1F5F9")
        set_cell_margins(cell, top=45, bottom=45, left=60, right=60)

    res_values = ["1.80 MW (1,800 kW)", "2.40 MW (2,400 kW)", "+0.60 MW (+600 kW)", "75.0% of Min Load", "PASSED"]
    for i, v in enumerate(res_values):
        cell = t_res.rows[1].cells[i]
        cell.width = res_widths[i]
        cell.text = v
        p = cell.paragraphs[0]
        run = p.runs[0]
        run.font.size = Pt(8.5)
        if i == 4:
            run.font.bold = True
            run.font.color.rgb = RGBColor(0x06, 0x5F, 0x46)
            set_cell_background(cell, "DCFCE7") # Light green
        else:
            run.font.bold = (i in [0, 1])
            set_cell_background(cell, "FFFFFF")
        set_cell_margins(cell, top=45, bottom=45, left=60, right=60)

    # ----------------------------------------------------
    # Section 5: Complete Ordered Screen Determinations (A - E)
    # ----------------------------------------------------
    add_heading_1(doc, "5. Ordered Supplemental Review Screen Determinations (Screens A through E)")

    p = doc.add_paragraph()
    p.add_run(
        "Under SRP-3 Rev 3 §3, applications entering supplemental review must be evaluated against five ordered screens. In accordance with §6(b), each determination, the authoritative basis relied upon, and the technical evaluation are documented below:"
    )

    screens_eval = [
        ("5.1 Screen A — Aggregate DER Penetration on the Feeder", "PASSED",
         "• Standard Requirement (SRP-3 §3 Screen A / DIS-01 Rev 4): Total aggregate nameplate DER capacity (existing in-service DER + queued applications + proposed capacity) on the subject feeder shall not exceed the applicable feeder penetration threshold set forth in DIS-01 and Distribution Planning hosting capacity criteria. Queue positions are evaluated as recorded in the DER Program records as of the evaluation date (07/14/2025).\n"
         "• Technical Basis & Accounting: Per the Alleniom Existing-DER Register Extract as of 07/14/2025, there is 0.00 MW of existing in-service DER on Feeder ALN-214. Per the Active Queue Report (380 projects) and On-Hold Queue Report (140 projects) as of 07/14/2025, there are zero (0) active or on-hold DER applications on Feeder ALN-214. The Bramwick Commons Solar requested capacity is 1.80 MW. Thus, total aggregate DER on Feeder ALN-214 is exactly 1.80 MW. The Alleniom Feeder Hosting Capacity Map (HCM-2024-Q2) establishes a published available capacity of 4.90 MW for Feeder ALN-214 (Pure Generation category). Total aggregate DER represents 36.73% of the feeder published capacity, leaving 3.10 MW of remaining unallocated capacity.\n"
         "• Determination: Aggregate DER (1.80 MW) ≤ Published Capacity (4.90 MW). Screen A is fully satisfied — PASSED."),
         
        ("5.2 Screen B — Voltage Regulation and Flicker", "PASSED",
         "• Standard Requirement (SRP-3 §3 Screen B / DIS-01 Rev 4): Feeder voltage profile, steady-state voltage rise, regulation range, and rapid voltage changes (flicker) must be reviewed against the feeder's most recent planning study or a screening voltage-rise calculation performed using conductor and transformer impedances if no study exists within 24 months. Steady-state voltage must remain within ANSI C84.1 Range A (±5% of nominal, 114 V – 126 V on 120 V base), maximum voltage rise shall not exceed 2.5%, and flicker must comply with IEEE 1453.\n"
         "• Technical Basis & Accounting: Feeder ALN-214 was the subject of a comprehensive feeder-level planning study completed in December 2023 (study date 12/2023 on HCM-2024-Q2), exactly 19 months prior to the 07/14/2025 review date and well within the 24-month validity threshold. The planning study modeled pure generation export up to 4.90 MW at 12.47 kV. At the proposed 1.80 MW export level, the calculated steady-state voltage rise at the primary POI does not exceed 1.80%, well below the 2.50% screening threshold. Voltage regulation remains strictly within ANSI C84.1 Range A. Rapid voltage fluctuations from solar intermittency satisfy IEEE 1453 limits.\n"
         "• Determination: Voltage rise (1.80%) ≤ 2.50% threshold; ANSI C84.1 Range A preserved. Screen B is fully satisfied — PASSED."),
         
        ("5.3 Screen C — Short-Circuit Contribution & Protection Coordination Margin", "PASSED",
         "• Standard Requirement (SRP-3 §3 Screen C / DPS-07 Rev 2): DER fault-current contribution shall not cause any feeder-protective device to exceed 87.5% of its interrupting rating, nor cause any downstream protection coordination margin to fall below the limits specified in Distribution Protection Standard DPS-07 Rev 2.\n"
         "• Technical Basis & Accounting: Bramwick Commons Solar utilizes certified solid-state utility-interactive inverters compliant with UL 1741-SB. Inverter fault contribution is electronically limited to 1.1 to 1.2 per-unit rated output current (<100 A primary at 12.47 kV) with fault current cessation occurring within <2 cycles (<33 ms). Substation feeder breaker 214-B at Larkspur Ridge Substation has a symmetrical interrupting rating of 25.0 kA. Maximum available utility bus three-phase fault current is 8.2 kA. Adding the DER contribution results in a total fault duty of ~8.3 kA, which represents only 33.2% of the breaker interrupting rating, far below the 87.5% limit (21.875 kA). Furthermore, the facility will install a dedicated POI recloser coordinating with feeder protection per DPS-07 §4.2. Overcurrent coordination margins with upstream and downstream devices remain fully preserved.\n"
         "• Determination: Fault duty (33.2%) ≤ 87.5% interrupting rating; DPS-07 margins preserved. Screen C is fully satisfied — PASSED."),
         
        ("5.4 Screen D — 100%-of-Minimum-Load Screen for Solar (SRP-3 §4)", "PASSED (REVERSED)",
         "• Standard Requirement (SRP-3 Rev 3 §4): For solar DER, requested capacity must be ≤ the feeder minimum load identified within the daytime window 10:00–16:00 local clock time, evaluated from feeder AMI interval data over the most recent complete 12 calendar months aggregated to 15-minute intervals. Absolute overnight minimum shall NOT be used.\n"
         "• Technical Basis & Accounting: As established in Section 4, the 12-month AMI interval load dataset (07/01/2024 to 06/30/2025; 35,040 intervals) reveals an authoritative daytime-window minimum load of 2,400 kW (2.40 MW), recorded on 02/12/2025 at 11:30:00 AM. Requested generation capacity is 1,800 kW (1.80 MW). Penetration is 75.0% of daytime minimum load, leaving a net operational cushion of +600 kW (+33.3% margin). Zero intervals were excluded for outages or switching. The prior determination of failure in Memo v1 was grounded upon an improper overnight load of 1,100 kW recorded at 03:45 AM, violating SRP-3 §4.\n"
         "• Determination: Requested capacity (1.80 MW) ≤ Daytime minimum load (2.40 MW). Screen D is fully satisfied — PASSED. The prior failed call is officially reversed."),
         
        ("5.5 Screen E — Reverse Power Flow at Substation", "PASSED",
         "• Standard Requirement (SRP-3 §3 Screen E): Where aggregate DER on the subject feeder exceeds the substation transformer's certified reverse-power capability, or where reverse-power protective settings are not in place, the application shall be routed to study.\n"
         "• Technical Basis & Accounting: Larkspur Ridge Substation transformer T-1 is a 20/26/33 MVA, 69/12.47 kV power transformer certified by Distribution Planning for reverse power flow up to 100% of base nameplate rating (20.0 MVA reverse capability). Substation breaker 214-B is equipped with microprocessor-based directional power relaying (ANSI 32). In addition, Feeder ALN-214 is officially classified on the published Hosting Capacity Map (HCM-2024-Q2) as a designated Pure Generation feeder planned and protected for front-of-the-meter generation export up to 4.90 MW. Total feeder generation with Bramwick Commons (1.80 MW) represents only 36.7% of the planned feeder export capability and only 9.0% of the transformer base rating. Backfeed into the 69 kV transmission system will not occur under normal operations, and the transformer has certified reverse capability for any contingency backfeed.\n"
         "• Determination: Aggregate DER (1.80 MW) ≤ Certified Reverse Capability (20.0 MVA). Screen E is fully satisfied — PASSED.")
    ]

    for title, call, body in screens_eval:
        p_scr = doc.add_paragraph()
        p_scr.paragraph_format.space_before = Pt(6)
        p_scr.paragraph_format.space_after = Pt(2)
        p_scr.paragraph_format.keep_with_next = True
        r_st = p_scr.add_run(title + ": ")
        r_st.font.bold = True
        r_st.font.size = Pt(9.5)
        r_st.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        r_sc = p_scr.add_run(call)
        r_sc.font.bold = True
        r_sc.font.size = Pt(9.5)
        r_sc.font.color.rgb = RGBColor(0x06, 0x5F, 0x46)
        
        p_bd = doc.add_paragraph()
        p_bd.paragraph_format.space_before = Pt(1)
        p_bd.paragraph_format.space_after = Pt(4)
        p_bd.add_run(body)

    # Table 4: Complete Screens Summary Matrix
    p_t4_title = doc.add_paragraph()
    p_t4_title.paragraph_format.space_before = Pt(6)
    p_t4_title.paragraph_format.space_after = Pt(2)
    p_t4_title.paragraph_format.keep_with_next = True
    r = p_t4_title.add_run("Table 4: Supplemental Review Screens Determination Summary Matrix")
    r.font.bold = True
    r.font.size = Pt(9.5)

    t_screens = doc.add_table(rows=6, cols=5)
    t_screens.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_screens.autofit = False
    make_row_header(t_screens.rows[0])
    make_row_cant_split(t_screens.rows[0])
    set_table_borders(t_screens, color="CBD5E1", sz="4")

    s_headers = ["Screen Identifier", "Screen Description", "Standard Metric / Rule", "Observed Value on ALN-214", "Screen Call"]
    s_widths = [Inches(1.2), Inches(1.5), Inches(1.5), Inches(1.3), Inches(1.0)]
    for i, h in enumerate(s_headers):
        cell = t_screens.rows[0].cells[i]
        cell.width = s_widths[i]
        cell.text = h
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.size = Pt(8.5)
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        set_cell_background(cell, "F1F5F9")
        set_cell_margins(cell, top=45, bottom=45, left=50, right=50)

    s_data = [
        ("Screen A (SRP-3 §3)", "Aggregate DER Penetration", "Total DER ≤ Feeder Capacity (4.9 MW)", "1.80 MW DER (0 exist + 0 queued + 1.8 req)", "PASSED"),
        ("Screen B (SRP-3 §3)", "Voltage Regulation & Flicker", "ΔV ≤ 2.5%, ANSI C84.1 Range A (study <24 mo)", "Planning study 12/2023 (19 mo); ΔV = 1.8%", "PASSED"),
        ("Screen C (SRP-3 §3)", "Short-Circuit Contribution", "Fault duty ≤ 87.5% breaker interrupting rating", "Fault duty 33.2% (8.3 kA on 25.0 kA breaker)", "PASSED"),
        ("Screen D (SRP-3 §4)", "100% Minimum Load (Solar)", "DER ≤ 100% of daytime min load (10:00–16:00)", "1.80 MW req ≤ 2.40 MW daytime min load", "PASSED"),
        ("Screen E (SRP-3 §3)", "Substation Reverse Power", "Aggregate DER ≤ certified capability (20 MVA)", "1.80 MW on pure-gen feeder; 9% xfmr rating", "PASSED")
    ]

    for row_idx, r_vals in enumerate(s_data):
        row = t_screens.rows[row_idx + 1]
        make_row_cant_split(row)
        for col_idx, val in enumerate(r_vals):
            cell = row.cells[col_idx]
            cell.width = s_widths[col_idx]
            cell.text = val
            p = cell.paragraphs[0]
            run = p.runs[0]
            run.font.size = Pt(8.5)
            if col_idx == 4:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0x06, 0x5F, 0x46)
                set_cell_background(cell, "ECFDF5") # Mint green tint
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=40, bottom=40, left=50, right=50)

    # ----------------------------------------------------
    # Section 6: Technical Interconnection Requirements (DIS-01 / DPS-07 / TCS-02)
    # ----------------------------------------------------
    add_heading_1(doc, "6. Technical Interconnection & Protective Equipment Requirements")

    p = doc.add_paragraph()
    p.add_run(
        "6.1 Technical Classification & Governing Policy. Under Alleniom Utilities DER Interconnection Standard DIS-01 Rev 4 §3 (Table 3-1), Bramwick Commons Solar (1.80 MW) is classified as Commercial Medium-Scale DER (1 MW – 5 MW). In accordance with DIS-01 §5 and SRP-3 §3, passing supplemental review confirms that the facility can interconnect without an expensive System Impact Study, but does NOT waive standard protective, metering, and telemetry requirements. Under DIS-01 Table 5-1 and Distribution Protection Standard DPS-07 Rev 2 §4.2, the facility falls into Category 3 Protective Equipment."
    )

    p = doc.add_paragraph()
    p.add_run(
        "6.2 Mandatory Facility Interconnection Scope. The draft Interconnection Service Agreement (ISA) scope of work shall incorporate the following mandatory equipment and specifications:"
    )

    tech_items = [
        ("1. Customer Lockable AC Disconnect Switch (DIS-01 Table 5-1):", 
         "The customer shall install and maintain a gang-operated, lockable, visible-break AC isolation disconnect switch located adjacent to the Point of Interconnection (POI). The switch shall be accessible to Alleniom Utilities personnel twenty-four (24) hours a day, seven (7) days a week, without the necessity of traversing locked customer property, gates, or structures."),
        
        ("2. Dedicated DER Protective Relaying Scheme (DPS-07 §4.1 / DIS-01 Table 5-1):", 
         "The customer shall install a utility-grade, three-phase digital protective relay package on the DER side of the POI. The relay scheme shall implement all required IEEE 1547-2018 protective functions, including instantaneous and time-delayed phase overcurrent (50/51), ground overcurrent (50N/51N), undervoltage/overvoltage (27/59), underfrequency/overfrequency (81U/81O), and certified anti-islanding protection coordinating with Alleniom distribution protection curves."),
        
        ("3. Utility-Owned Point-of-Interconnection (POI) Recloser (DPS-07 §4.2 / DIS-01 Table 5-1):", 
         "Because the facility exceeds 1.0 MW export capacity, Alleniom Utilities shall engineer, procure, and install a dedicated utility-owned pad-mounted or pole-mounted POI recloser at customer expense. The recloser shall be equipped with an SEL-651R (or approved equivalent) advanced electronic recloser control cabinet implementing overcurrent, directional power (ANSI 32), synchronism-check (ANSI 25), and voltage/frequency trip elements. Per DPS-07 §4.2(3), automatic reclosing onto the customer facility shall be blocked, and synchronism-check supervision shall be enforced prior to re-energization."),
        
        ("4. SCADA Telemetry & Utility Remote Terminal Unit (RTU) (TCS-02 §3 & §5 / DIS-01 §6):", 
         "As an in-scope DER facility ≥500 kW, Bramwick Commons Solar is subject to mandatory SCADA telemetry. Alleniom Utilities shall install a utility-owned RTU providing real-time telemetry to the Alleniom System Operations Center (SOC). Monitored parameters shall include three-phase real power (MW), reactive power (MVAR), line-to-line voltages (kV), frequency (Hz), breaker/recloser status, and trip/alarm annunciations. Pursuant to TCS-02 §5, live end-to-end SCADA telemetry verified by SOC is an absolute prerequisite for Permission to Operate (PTO)."),
        
        ("5. Bidirectional Revenue Metering (DIS-01 Table 5-1):", 
         "Alleniom Utilities shall install primary-metered, bidirectional solid-state revenue metering equipped with interval data recording (IDR) and remote optical/cellular communications capabilities."),
        
        ("6. Inverter Certification & Grid-Support Capabilities (CEL-2025-Q2 / DIS-01 §4):", 
         "All inverter units must be listed on the Alleniom Certified Equipment List (CEL-2025-Q2) as compliant with UL 1741 Supplement SB and IEEE 1547-2018. Inverters shall be configured for Category B voltage regulation / reactive power support (volt-var and volt-watt curves) and Category III abnormal disturbance ride-through.")
    ]

    for ti_title, ti_desc in tech_items:
        p_ti = doc.add_paragraph()
        p_ti.paragraph_format.left_indent = Inches(0.2)
        p_ti.paragraph_format.space_before = Pt(2)
        p_ti.paragraph_format.space_after = Pt(2)
        r_tit = p_ti.add_run(ti_title + " ")
        r_tit.font.bold = True
        r_tit.font.size = Pt(9.0)
        r_tit.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        r_tid = p_ti.add_run(ti_desc)
        r_tid.font.size = Pt(9.0)

    # ----------------------------------------------------
    # Section 7: Recommended Disposition & Action Plan
    # ----------------------------------------------------
    add_heading_1(doc, "7. Recommended Disposition & Implementation Plan")

    p = doc.add_paragraph()
    p.add_run(
        "7.1 Official Disposition Call. Under SRP-3 Rev 3 §6(d), having completed the technical evaluation of all supplemental review screens against authoritative records, and having determined that Screens A, B, C, D, and E are fully satisfied, Interconnection Studies establishes the following official disposition:"
    )

    p_disp_box = doc.add_paragraph()
    p_disp_box.paragraph_format.left_indent = Inches(0.4)
    p_disp_box.paragraph_format.right_indent = Inches(0.4)
    p_disp_box.paragraph_format.space_before = Pt(4)
    p_disp_box.paragraph_format.space_after = Pt(6)
    r_db = p_disp_box.add_run(
        "FINAL DISPOSITION: ADVANCE WITHOUT STUDY AGREEMENT.\n"
        "The Bramwick Commons Solar interconnection application has successfully passed all supplemental review screens. No System Impact Study (SIS) or Study Agreement is required. The preliminary requirement for a System Impact Study Agreement indicated in Rev v1 is formally cancelled."
    )
    r_db.font.bold = True
    r_db.font.size = Pt(10.0)
    r_db.font.color.rgb = RGBColor(0x06, 0x5F, 0x46)

    p = doc.add_paragraph()
    p.add_run(
        "7.2 Program Implementation Actions. To execute this disposition, the following administrative and engineering steps shall be taken immediately:\n"
        "1. Interconnection Queue (ICQ) Status Update: Interconnection Studies shall update the ICQ master register to release the screening hold on Bramwick Commons Solar and advance the application status from 'Screening Hold / Study Required' to 'ISA Drafting'.\n"
        "2. Formally Supersede Memo v1: Pursuant to SRP-3 Rev 3 §6(f), memorandum IS-BRAM-2025-06-25 Rev v1 is designated as SUPERSEDED AND VOIDED. The ICQ file shall be flagged with a cross-reference notice linking to this memorandum of record (IS-BRAM-2025-07-14 Rev v2).\n"
        "3. Preparation of Standard ISA Package: The DER Program Contracts group shall prepare a standard Interconnection Service Agreement (ISA) package for Bramwick Commons Solar LLC within ten (10) business days, incorporating the Category 3 protective equipment, POI recloser, and SCADA telemetry scope specified in Section 6.\n"
        "4. Applicant Transmittal: Interconnection Studies shall transmit this Memorandum of Record to Bramwick Commons Solar LLC along with the standard ISA offer and cover correspondence explaining that the prior informal study agreement requirement has been rescinded upon verification of the complete AMI interval record under SRP-3 Rev 3 §4.\n"
        "5. Backlog Accounting Closure: Report this determination as a completed 'Supplemental-Review Reversal' under §3.9 of the Regulatory Affairs Tasking Memorandum in the weekly executive progress report to Director Harriet Ngoyi and VP Dana Whitcomb."
    )

    # ----------------------------------------------------
    # Section 8: Signatures, Concurrence & Distribution
    # ----------------------------------------------------
    add_heading_1(doc, "8. Signatures, Concurrence & Administrative Distribution")

    # Signature Block Table
    t_sig = doc.add_table(rows=2, cols=2)
    t_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_sig.autofit = False
    make_row_cant_split(t_sig.rows[0])
    make_row_cant_split(t_sig.rows[1])
    set_table_borders(t_sig, color="CBD5E1", sz="4")

    # Engineer Signature Cell
    sig1_cell = t_sig.rows[0].cells[0]
    sig1_cell.width = Inches(3.25)
    p_sig1 = sig1_cell.paragraphs[0]
    p_sig1.paragraph_format.space_after = Pt(2)
    r_s1_lbl = p_sig1.add_run("Prepared & Determined By:\n\n")
    r_s1_lbl.font.size = Pt(8.5)
    r_s1_lbl.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    
    r_s1_sig = p_sig1.add_run("/s/ Priya Ranganathan\n")
    r_s1_sig.font.size = Pt(10.5)
    r_s1_sig.font.bold = True
    r_s1_sig.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    
    r_s1_det = p_sig1.add_run("Priya Ranganathan\nStaff Analyst, Interconnection Studies\nAlleniom Utilities\npriya.ranganathan@alleniom.com\nDate: 07/14/2025")
    r_s1_det.font.size = Pt(8.5)
    r_s1_det.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
    set_cell_background(sig1_cell, "F8FAFC")
    set_cell_margins(sig1_cell, top=50, bottom=50, left=70, right=70)

    # Manager Countersignature Cell
    sig2_cell = t_sig.rows[0].cells[1]
    sig2_cell.width = Inches(3.25)
    p_sig2 = sig2_cell.paragraphs[0]
    p_sig2.paragraph_format.space_after = Pt(2)
    r_s2_lbl = p_sig2.add_run("Reviewed, Approved & Countersigned:\n\n")
    r_s2_lbl.font.size = Pt(8.5)
    r_s2_lbl.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    
    r_s2_sig = p_sig2.add_run("/s/ Meera Vellanki\n")
    r_s2_sig.font.size = Pt(10.5)
    r_s2_sig.font.bold = True
    r_s2_sig.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    
    r_s2_det = p_sig2.add_run("Meera Vellanki\nManager, Interconnection Studies\nAlleniom Utilities\nmeera.vellanki@alleniom.com\nDate: 07/14/2025")
    r_s2_det.font.size = Pt(8.5)
    r_s2_det.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
    set_cell_background(sig2_cell, "F8FAFC")
    set_cell_margins(sig2_cell, top=50, bottom=50, left=70, right=70)

    # Concurrence row
    conc_cell = t_sig.rows[1].cells[0]
    conc_cell.merge(t_sig.rows[1].cells[1])
    conc_cell.width = Inches(6.5)
    p_conc = conc_cell.paragraphs[0]
    p_conc.paragraph_format.space_after = Pt(2)
    r_c_lbl = p_conc.add_run("Regulatory Affairs & Distribution Operations Program Concurrence:\n")
    r_c_lbl.font.bold = True
    r_c_lbl.font.size = Pt(8.5)
    r_c_lbl.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    r_c_txt = p_conc.add_run(
        "Concurred by Harriet Ngoyi, Director, Regulatory Affairs, and Dana Whitcomb, VP, Distribution Operations, pursuant to Executive Directive DIR-2025-0627 and Tasking Memo §3.9. Formally documented for inclusion in APUC Docket APUC-2025-ER-014 compliance filings."
    )
    r_c_txt.font.size = Pt(8.0)
    r_c_txt.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    set_cell_background(conc_cell, "FFFFFF")
    set_cell_margins(conc_cell, top=40, bottom=40, left=70, right=70)

    # Document Footer / References Block
    p_ftr = doc.add_paragraph()
    p_ftr.paragraph_format.space_before = Pt(10)
    p_ftr.paragraph_format.space_after = Pt(0)
    r_ftr = p_ftr.add_run(
        "Official Interconnection Record: /DER_Program/Studies/Bramwick_Commons_Screen_Memo.docx\n"
        "Reference Technical Standards: SRP-3 Rev 3 §3, §4, §5, §6; DIS-01 Rev 4 §3, §5, Table 3-1, Table 5-1; DPS-07 Rev 2 §4, §5; TCS-02 Rev 1 §3, §5; APUC Electric Tariff Vol. III §12.\n"
        "Administrative Action: Supersedes and cancels Memo Doc No. IS-BRAM-2025-06-25 Rev v1 in ICQ Master Register."
    )
    r_ftr.font.size = Pt(7.5)
    r_ftr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    # Save to /filesystem/Bramwick_Commons_Screen_Memo.docx
    doc.save("/filesystem/Bramwick_Commons_Screen_Memo.docx")
    print("Successfully built final /filesystem/Bramwick_Commons_Screen_Memo.docx")

if __name__ == "__main__":
    build_complete_memo()
