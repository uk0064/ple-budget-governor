import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def create_document():
    doc = docx.Document()

    # Page Margins: 1 inch all sides
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.different_first_page_header_footer = False

        # Configure Header
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hp.paragraph_format.space_before = Pt(0)
        hp.paragraph_format.space_after = Pt(0)
        hrun = hp.add_run("Alleniom Utilities — DER Program Office  |  Docket PXA-2023-0629 (Feeder ALN-072)")
        hrun.font.name = "Calibri"
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(120, 120, 120)

        # Configure Footer
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fp.paragraph_format.space_before = Pt(0)
        fp.paragraph_format.space_after = Pt(0)
        
        frun1 = fp.add_run("Corwyn Office Complex PV — Permission to Operate Engineering Determination (07/14/2025)   |   Page ")
        frun1.font.name = "Calibri"
        frun1.font.size = Pt(8.5)
        frun1.font.color.rgb = RGBColor(120, 120, 120)

        fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:color w:val="787878"/><w:sz w:val="17"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>' % nsdecls('w'))
        fp._p.append(fld1)
        
        frun2 = fp.add_run(' of ')
        frun2.font.name = 'Calibri'
        frun2.font.size = Pt(8.5)
        frun2.font.color.rgb = RGBColor(120, 120, 120)
        
        fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:color w:val="787878"/><w:sz w:val="17"/></w:rPr><w:t>12</w:t></w:r></w:fldSimple>' % nsdecls('w'))
        fp._p.append(fld2)

    # Color Palette Definitions
    NAVY = RGBColor(31, 78, 121)      # Primary Accent: #1F4E79
    SLATE = RGBColor(89, 89, 89)      # Muted/Secondary: #595959
    CHARCOAL = RGBColor(38, 38, 38)   # Body Text: #262626
    DARK_RED = RGBColor(150, 0, 0)
    DARK_GREEN = RGBColor(0, 100, 0)

    HEX_NAVY = "1F4E79"
    HEX_LIGHT_BG = "F2F4F7"
    HEX_BORDER = "D3D3D3"
    HEX_LIGHT_GREEN = "EBF5FB"
    HEX_WHITE = "FFFFFF"

    # Helper XML functions
    def set_cell_background(cell, fill_hex):
        tcPr = cell._element.get_or_add_tcPr()
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
        tcPr.append(shd)

    def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
        tcPr = cell._element.get_or_add_tcPr()
        tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
        tcPr.append(tcMar)

    def set_table_borders(table, color=HEX_BORDER, sz="4", val="single"):
        tblPr = table._element.xpath('w:tblPr')
        if tblPr:
            borders = parse_xml(f'<w:tblBorders {nsdecls("w")}><w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideV w:val="none"/><w:left w:val="none"/><w:right w:val="none"/></w:tblBorders>')
            tblPr[0].append(borders)

    def set_table_row_properties(table):
        for i, row in enumerate(table.rows):
            trPr = row._tr.get_or_add_trPr()
            trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            if i == 0:
                trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

    def add_para(text="", space_before=0, space_after=4, line_spacing=1.15, bold=False, italic=False, font_size=11, color_rgb=CHARCOAL, align=WD_ALIGN_PARAGRAPH.LEFT):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if text:
            run = p.add_run(text)
            run.bold = bold
            run.italic = italic
            run.font.name = 'Calibri'
            run.font.size = Pt(font_size)
            run.font.color.rgb = color_rgb
        return p

    def add_heading_1(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = 'Calibri'
        run.font.size = Pt(13.5)
        run.font.color.rgb = NAVY
        return p

    def add_heading_2(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = 'Calibri'
        run.font.size = Pt(11.5)
        run.font.color.rgb = NAVY
        return p

    def add_callout(text, bold_prefix="", fill_hex=HEX_LIGHT_BG, border_color_hex=HEX_NAVY):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        tbl.columns[0].width = Inches(6.5)
        cell = tbl.cell(0, 0)
        set_cell_background(cell, fill_hex)
        set_cell_margins(cell, top=140, bottom=140, left=200, right=200)
        tcPr = cell._element.get_or_add_tcPr()
        borders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color_hex}"/><w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/></w:tcBorders>')
        tcPr.append(borders)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r1 = p.add_run(bold_prefix)
            r1.bold = True
            r1.font.name = 'Calibri'
            r1.font.size = Pt(10.5)
            r1.font.color.rgb = NAVY
        r2 = p.add_run(text)
        r2.font.name = 'Calibri'
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = CHARCOAL
        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # -------------------------------------------------------------
    # HEADER BLOCK
    # -------------------------------------------------------------
    add_para("ALLENIOM UTILITIES — DER PROGRAM OFFICE", bold=True, font_size=12, color_rgb=NAVY, space_after=1)
    add_para("4200 Veldmere Boulevard, Halston, Alleron 01HA  ·  (612) 555-0100  ·  alleniom.com", font_size=9, color_rgb=SLATE, space_after=12)
    add_para("ENGINEERING MEMORANDUM & TECHNICAL DETERMINATION", bold=True, font_size=14, color_rgb=NAVY, space_after=12)

    # Metadata Table
    meta_table = doc.add_table(rows=6, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    meta_table.columns[0].width = Inches(1.4)
    meta_table.columns[1].width = Inches(5.1)
    set_table_borders(meta_table, color="CCCCCC", sz="4", val="single")

    meta_rows = [
        ("TO:", "Lena Kovalchuk, SOC Shift Supervisor, System Operations Center"),
        ("FROM:", "Reviewing Engineer, P.E., DER Program Office (Alleron P.E. License #PE-04182)"),
        ("DATE:", "July 14, 2025"),
        ("SUBJECT:", "Permission to Operate (PTO) Technical & Regulatory Determination — Corwyn Office Complex PV (PXA-2023-0629, Feeder ALN-072)"),
        ("RECORD BASELINE:", "July 14, 2025 (Program Record Close-Out)"),
        ("COPIES TO (CC):", "Meera Vellanki (Interconnection Studies Manager); Ivo Grantham (DER Planning Manager); Marcus Deele (SCADA/EMS Engineering); S. Rennick (Commissioning Coordinator); M. Halbrook, P.E. (Field Engineering); Dana Whitcomb (VP, Distribution Operations)")
    ]

    for i, (label, val) in enumerate(meta_rows):
        c0 = meta_table.cell(i, 0)
        c1 = meta_table.cell(i, 1)
        set_cell_background(c0, "F7F9FB")
        set_cell_margins(c0, top=60, bottom=60, left=100, right=100)
        set_cell_margins(c1, top=60, bottom=60, left=100, right=100)

        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(1)
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(label)
        r0.bold = True
        r0.font.name = 'Calibri'
        r0.font.size = Pt(10)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run(val)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(10)
        r1.font.color.rgb = CHARCOAL
        if label == "SUBJECT:":
            r1.bold = True

    add_para("", space_after=8)

    # -------------------------------------------------------------
    # 1.0 EXECUTIVE DETERMINATION
    # -------------------------------------------------------------
    add_heading_1("1.0 Executive Determination & Recommendation")
    
    add_callout(
        "DETERMINATION: Permission to Operate (PTO) CAN ISSUE on August 4, 2025, for Corwyn Office Complex PV (Application PXA-2023-0629, Feeder ALN-072), as requested by Corwyn Realty Partners. "
        "A rigorous, independent engineering audit of the complete program record as it stands on July 14, 2025, reveals ZERO technical, contractual, permitting, or regulatory deficiencies standing in the way of commercial energization. "
        "All statutory conditions precedent under Tariff Section 12, Interconnection Service Agreement (ISA) Article 6.2, Alleniom Distribution Interconnection Standard DIS-01 Rev 4, Telemetry & Communications Standard TCS-02, and Distribution Protection Standard DPS-07 have been fully satisfied and verified in the field.",
        bold_prefix="FORMAL PTO ACTION: "
    )

    add_para(
        "This memorandum provides the definitive technical and regulatory response from the DER Program Office to the System Operations Center (SOC) inquiry initiated by Shift Supervisor Lena Kovalchuk regarding whether Permission to Operate may issue on August 4, 2025, for the 700 kW (ac) photovoltaic canopy facility installed at 2400 Corwyn Parkway, Wrenford, Alleron. "
        "On July 10, 2025, Nadia Ferreira-Holt, Director of Property Operations for Corwyn Realty Partners, formally transmitted the customer's request for commercial operation commencement on August 4, 2025. "
        "Based upon an exhaustive evaluation of the project documentation, construction ledger, equipment listings, municipal certifications, and witness test logs closed out as of July 14, 2025, the DER Program Office concludes with professional certainty that the facility is fully prepared, safely isolated, code-compliant, and contractually authorized to operate in continuous parallel with the Alleniom Utilities distribution grid."
    )

    # -------------------------------------------------------------
    # 2.0 EXPRESS SCOPE EXCLUSIONS
    # -------------------------------------------------------------
    add_heading_1("2.0 Express Scope Exclusions (Matters Under Separate Review)")
    add_para(
        "In strict accordance with corporate operating directives and division of engineering authority, four specific subject areas associated with the Corwyn Office Complex PV interconnection remain under separate, specialized administrative and technical review and are expressly excluded from the determination and scope of this memorandum:"
    )

    exclusions = [
        ("1. RTU & POI Recloser Field Installation, Configuration, and Commissioning: ",
         "The physical installation, wiring, internal logic configuration, and point-to-point commissioning tests of the Company-owned Remote Terminal Unit (RTU) enclosure and the Point of Interconnection (POI) recloser at utility pole 2400-N are maintained and reviewed under the separate operating jurisdiction of SCADA/EMS Engineering (lead engineer: Marcus Deele) and Distribution Protection Engineering. While high-level confirmation that telemetry is live at the SOC console was verified for checklist sign-off, the detailed underlying test records remain outside the DER Program Office file."),
        ("2. POI Recloser Protection Settings & Coordination Study: ",
         "The specific operational trip curves, time-overcurrent pickups, reclosing sequences, and underlying distribution protection coordination study governing the Company POI recloser were formulated, issued, and sealed independently by Distribution Protection Engineering. Distribution Protection Engineering maintains these calculations, relay setting files, and coordination curves in its specialized protective relay archives outside these records."),
        ("3. Queue Position Administration: ",
         "The official administration of the site's queue position within the Alleniom Interconnection Queue is managed exclusively by Meera Vellanki, Interconnection Studies Manager, through the publication and certification of the weekly active queue reports. Docket PXA-2023-0629 was assigned queue position #42 upon filing on July 11, 2023, and is formally tracked in the corporate queue registry."),
        ("4. System Impact Study & Feeder Interconnection Conditions: ",
         "The comprehensive system impact study, hosting capacity analysis, thermal loading evaluations, and steady-state voltage impact assessments on feeder ALN-072 were performed by Ivo Grantham's DER Planning Group. The underlying modeling files, contingency analyses, and specific feeder baseline conditions are maintained independently in the DER Planning Group's archives.")
    ]

    for title, desc in exclusions:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        r_title = p.add_run(title)
        r_title.bold = True
        r_title.font.name = 'Calibri'
        r_title.font.size = Pt(10.5)
        r_title.font.color.rgb = NAVY
        r_desc = p.add_run(desc)
        r_desc.font.name = 'Calibri'
        r_desc.font.size = Pt(10.5)
        r_desc.font.color.rgb = CHARCOAL

    add_para(
        "Aside from these four expressly carved-out domains, no other engineering, protective, contractual, regulatory, environmental, or operational matters are under separate review. "
        "All other elements governing the lawful issuance of Permission to Operate reside squarely within the jurisdiction of the DER Program Office and form the basis of this evaluation."
    )

    # -------------------------------------------------------------
    # 3.0 FACILITY DESCRIPTION & TECHNICAL CHARACTERISTICS
    # -------------------------------------------------------------
    add_heading_1("3.0 Facility Description & Technical Characteristics")
    add_para(
        "The Corwyn Office Complex PV facility is an engineered commercial solar canopy generation system situated across five elevated parking canopy structures in the commercial office park's north parking lot at 2400 Corwyn Parkway in Wrenford, Alleron. "
        "The facility is classified as a Commercial Small-Scale DER under Alleniom Utilities Interconnection Standard DIS-01 Rev 4 (rated between 500 kW and 1,000 kW ac, Category 2). "
        "The electrical architecture, ratings, and equipment configurations as verified in the field and documented in the approved submittals are summarized in Table 1 below."
    )

    # Table 1: Technical Architecture
    t1 = doc.add_table(rows=11, cols=3)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    t1.autofit = False
    t1.columns[0].width = Inches(2.0)
    t1.columns[1].width = Inches(2.2)
    t1.columns[2].width = Inches(2.3)
    set_table_borders(t1)

    t1_headers = ["Subsystem / Element", "Design Specification / Model", "Field-Verified Rating / Parameters"]
    for j, h in enumerate(t1_headers):
        cell = t1.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    t1_data = [
        ("Photovoltaic Array Architecture", "Ardenne AM-550 High-Efficiency Monocrystalline Modules", "1,530 modules across 5 Canopies (C1–C5); 18 strings of 17 modules/canopy; 841.5 kW dc nameplate"),
        ("Inverter Fleet (5 Units)", "Vexlar VX-140C Utility-Interactive String Inverters", "5 × 140 kW ac = 700 kW ac aggregate nameplate; 480 V, 3-phase; 168 A rated FLA per unit; Firmware v4.2.7"),
        ("Array DC Combiner Boxes", "Ravenell RCB-12-1000 NEMA 4X Combiner Boxes", "10 total (2 per canopy); 1,000 V dc rated; equipped with 15 A string fuses and integrated DC disconnects"),
        ("AC Collection Switchboard", "Custom NEMA 3R Outdoor Distribution Switchboard (SWBD-PV)", "480Y/277 V, 1,200 A Cu bus, 1,200 A main breaker, five 225 A inverter branch breakers, 35 kA SCCR"),
        ("Inverter AC Disconnects", "Padlockable Visible-Break Switches (AD-C1 through AD-C5)", "480 V, 3-pole, 400 A frame with 225 A fuses; mounted at canopy support columns; utility-accessible"),
        ("Dedicated Step-Up Transformer", "Pad-Mounted Liquid-Filled GSU Transformer (T-1)", "750 kVA, 480Y/277 V secondary to 13.2 kV grounded-wye primary; Z = 5.75%; pad-mounted in secured yard"),
        ("Medium-Voltage Disconnect", "Pad-Mounted Load-Break Switch (PSW-1)", "15 kV, 200 A, 3-pole, visible-break, gang-operated, padlockable in open position; 65E current-limiting fuses"),
        ("Point of Interconnection (POI)", "Utility Pole 2400-N (Coincident POI and PCC)", "13.2 kV overhead distribution feeder ALN-072 out of Halston Substation; primary metering & POI recloser"),
        ("Auxiliary Station Power", "15 kVA Auxiliary Dry-Type Transformer (TX-1)", "480 V primary to 120/240 V 1-phase secondary feeding 100 A panel PP-1; dedicated 20 A ckt to RTU/recloser"),
        ("SCADA Telemetry UPS", "Corvane OL-1500R On-Line Double-Conversion UPS", "1,500 VA / 1,350 W; verified 5.5-hour continuous runtime under 135 VA RTU load (exceeds 4.0 hr requirement)")
    ]

    for i, row in enumerate(t1_data):
        for j, val in enumerate(row):
            cell = t1.cell(i+1, j)
            bg = HEX_LIGHT_BG if i % 2 == 1 else HEX_WHITE
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            r.font.name = 'Calibri'
            r.font.size = Pt(9.0)
            r.font.color.rgb = CHARCOAL
            if j == 0:
                r.bold = True

    set_table_row_properties(t1)
    add_para("", space_after=6)

    # -------------------------------------------------------------
    # 4.0 COMPREHENSIVE AUDIT OF THE RECORD
    # -------------------------------------------------------------
    add_heading_1("4.0 Comprehensive Audit of the Record as of July 14, 2025")
    add_para(
        "A rigorous, multi-point engineering audit of the project dossier and corporate operational registries was completed against all governing technical standards, tariff requirements, and statutory codes. "
        "The findings for each compliance domain are detailed below and summarized in Table 2."
    )

    # Table 2: Audit Checklist Matrix
    t2 = doc.add_table(rows=9, cols=4)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    t2.autofit = False
    t2.columns[0].width = Inches(1.5)
    t2.columns[1].width = Inches(1.5)
    t2.columns[2].width = Inches(2.2)
    t2.columns[3].width = Inches(1.3)
    set_table_borders(t2)

    t2_headers = ["Audit Domain", "Governing Rule / Standard", "Record Finding & Audit Evidence", "Compliance Status"]
    for j, h in enumerate(t2_headers):
        cell = t2.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    t2_data = [
        ("1. Interconnection Agreement", "Tariff §12.2; DIS-01 §7; ISA Art. 2 & 6", "ISA-Corwyn-Office-Complex executed 09/12/2024 by Dana Whitcomb and 09/10/2024 by Nadia Ferreira-Holt. 700 kW ac verified.", "SATISFIED (Fully Executed)"),
        ("2. Municipal / AHJ Electrical Permitting", "DIS-01 §6.2; Wrenford Municipal Code; NEC 2023", "City of Wrenford Permit WEP-25-0317 issued 05/27/2025; Certificate of Final Approval issued 07/02/2025 by Chief Inspector Achebe.", "SATISFIED (Final Approval)"),
        ("3. Equipment Certification & Listing", "Tariff §12.3; CEL-2025-Q2; UL 1741-SB; IEEE 1547", "Vexlar VX-140C listed on CEL-2025-Q2 (Inverters tab, Row 18); Certificate of Conformance VX-CC-25-0522 on file (CTL-24-1187).", "SATISFIED (CEL Listed)"),
        ("4. Witness Testing & Anti-Islanding", "ENG-PRC-014 Rev 3; DIS-01 §8; DPS-07 §5", "Witness test conducted 07/08/2025 under switching order DO-2025-0677; Record WT-0629-01 signed PASS; trip time 0.41s (limit 2.0s).", "SATISFIED (Passed, Zero Punch)"),
        ("5. Revenue Metering Installation", "Tariff §12.4; DIS-01 §6.4; Metering Dept Specs", "Primary bidirectional meter RM-0629 set and tested 07/08/2025 by Alleniom Metering; delivered/received registers verified.", "SATISFIED (Meter Set & Active)"),
        ("6. Telemetry & Communications", "TCS-02 §4; DIS-01 §6.3; SOC Display Specs", "Norstead NPC-38 RTU point-to-point accepted 07/08/2025 by Marcus Deele; live telemetry validated at SOC console by Lena Kovalchuk.", "SATISFIED (Live Telemetry at SOC)"),
        ("7. Auxiliary Power & UPS Backup", "TCS-02 §3.4; DPS-07 §4.2", "Station service TX-1/PP-1 verified; Corvane OL-1500R UPS tested for 5.5 hours backup under 135 VA load (exceeds 4.0 hr req).", "SATISFIED (5.5 hr Exceeds Req)"),
        ("8. Financial Ledger & Interconnection Queue", "Tariff §12.5; Queue Administration Rules", "Construction WO-44812 fully paid ($0.00 balance); listed as 'commissioning' in Active Queue Report; not on any hold logs.", "SATISFIED (Paid in Full, No Holds)")
    ]

    for i, row in enumerate(t2_data):
        for j, val in enumerate(row):
            cell = t2.cell(i+1, j)
            bg = HEX_LIGHT_BG if i % 2 == 1 else HEX_WHITE
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            r.font.name = 'Calibri'
            r.font.size = Pt(8.5)
            if j == 0:
                r.bold = True
                r.font.color.rgb = CHARCOAL
            elif j == 3:
                r.bold = True
                r.font.color.rgb = DARK_GREEN
            else:
                r.font.color.rgb = CHARCOAL

    set_table_row_properties(t2)
    add_para("", space_after=6)

    # Narrative expansions for Section 4
    add_heading_2("4.1 Interconnection Service Agreement & Tariff Status")
    add_para(
        "The Interconnection Service Agreement (ISA-Corwyn-Office-Complex, Rev Final) was fully executed on September 12, 2024, by Dana Whitcomb, Vice President of Distribution Operations, on behalf of Alleniom Utilities, following execution on September 10, 2024, by Nadia Ferreira-Holt, Director of Property Operations, on behalf of Corwyn Realty Partners. "
        "Article 2.4 specifies an approved Maximum Export Capacity of 700 kW (ac) at the 13.2 kV Point of Interconnection on feeder ALN-072. "
        "The as-built generation facility comprises five (5) Vexlar VX-140C inverters rated at 140 kW ac each, exactly matching the 700 kW ac contractual export rating. "
        "There have been no capacity modifications, facility reconfigurations, or ownership transfers since execution, and no ISA amendments are required under Tariff Section 12.6 or DIS-01 Section 7."
    )

    add_heading_2("4.2 Authority Having Jurisdiction (AHJ) Permitting & Final Approval")
    add_para(
        "Electrical construction was authorized by the City of Wrenford Department of Inspections under Electrical Permit WEP-25-0317, issued on May 27, 2025. "
        "Municipal electrical inspectors conducted phased field inspections covering underground conduit and trenching (passed 06/03/2025), transformer foundation pads and ground ring (passed 06/09/2025), canopy rough-in wiring (passed 06/16/2025), and equipment setting and labeling (passed 06/23/2025). "
        "On July 2, 2025, Chief Electrical Inspector Dolores Achebe conducted the final electrical inspection and formally issued the Certificate of Final Approval for WEP-25-0317. "
        "The certificate expressly certifies full compliance with the 2023 National Electrical Code (NEC) and Wrenford Municipal Code, stating unconditionally: 'The permitted work may be energized and operated in parallel with the utility on the utility\'s permission.' "
        "A certified copy of this final approval is archived in the DER Program Office record."
    )

    add_heading_2("4.3 Certified Equipment List (CEL) & Manufacturer Conformance")
    add_para(
        "Under Tariff Section 12.3 and DIS-01 Section 5.1, all generation and interconnection equipment must be listed on the Company's Certified Equipment List (CEL) or pass supplemental laboratory evaluation. "
        "Audit of the active Certified Equipment List (CEL-2025-Q2, effective April 30, 2025) confirms that the Vexlar VX-140C inverter is officially listed under the 'Inverters' tab at Row 18, carrying an effective listing date of September 16, 2024, with note 'Carried from prior edition'. "
        "Furthermore, Vexlar Energy Systems submitted an official Certificate of Conformance (Certificate No. VX-CC-25-0522, dated May 22, 2025, executed by Quality Assurance Manager Ingrid Marsh) certifying that inverter serial numbers VX140C-25-03311, VX140C-25-03312, VX140C-25-03315, VX140C-25-03318, and VX140C-25-03320 installed at Corwyn Parkway conform to UL 1741-SB (3rd Edition, Rev. 2021) and IEEE 1547-2018 (Category III abnormal performance and Category B normal performance) under Conformance Testing Laboratories Test Report CTL-24-1187. "
        "All five inverters operate with certified firmware build v4.2.7."
    )

    add_heading_2("4.4 Witness Testing & Anti-Islanding Verification")
    add_para(
        "In accordance with Alleniom Engineering Procedure ENG-PRC-014 Rev 3 (DER Witness Testing and Commissioning Procedure), witness testing was determined to be mandatory for this facility due to the incorporation of customer-owned medium-voltage switchgear and molded-case circuit breakers acting as protective interconnection elements that are not self-contained within CEL-listed package assemblies. "
        "The formal witness test was conducted on Tuesday, July 8, 2025, from 08:10 to 15:35, authorized under Distribution Operations switching order DO-2025-0677 and observed remotely in real time by SOC Shift Supervisor Lena Kovalchuk. "
        "The test team comprised M. Halbrook, P.E. (Alleniom DER Field Engineering, AFE-1042), S. Rennick (Alleniom Commissioning Coordinator), K. Osei (Brantley Electric Company, Alleron EC-12306), and T. Lindgren (Vexlar Energy Systems Field Service Representative)."
    )
    add_para(
        "Calibrated test instrumentation included a Hioki PQ3198 Power Quality Analyzer (S/N 230418771, calibration certified 02/12/2025, due 02/12/2026), a Fluke 1738 Three-Phase Power Logger (S/N 44120871, calibration certified 11/20/2024, due 11/20/2025), and Vexlar VX-Service Software v3.8. "
        "Field testing successfully verified: (1) Inverter overvoltage trips OV2 (cleared in 0.13–0.14 s vs. 0.16 s limit) and OV1 (cleared in 12.8–12.9 s vs. 13.0 s limit); (2) Undervoltage trips UV2 (cleared in 1.96–1.98 s vs. 2.0 s limit) and UV1 (cleared in 20.7–20.9 s vs. 21.0 s limit); (3) Frequency trips OF2/UF2 (cleared in 0.14–0.15 s vs. 0.16 s limit) and OF1/UF1 (cleared in 299.4–299.7 s vs. 300.0 s limit); (4) IEEE 1547 Category III fault ride-through capabilities; (5) Proper operation, phase labeling, and visible-break physical locks on AC disconnect switches AD-C1 through AD-C5 and medium-voltage switch PSW-1."
    )
    add_para(
        "Most critically, facility anti-islanding protection was confirmed by opening the Company POI recloser under load while the facility was generating at 608 kW ac aggregate output (INV-C1: 118 kW; INV-C2: 124 kW; INV-C3: 121 kW; INV-C4: 126 kW; INV-C5: 119 kW). "
        "All five inverters detected the loss of grid and ceased export in 0.41 seconds (C1), 0.44 seconds (C2), 0.43 seconds (C3), 0.39 seconds (C4), and 0.46 seconds (C5), well below the 2.0-second statutory ceiling established by IEEE 1547-2018 and DIS-01 Section 8.4. "
        "Upon reclosing the POI recloser, all five inverters strictly observed their enter-service reconnection delays, resuming power generation after 302, 301, 303, 302, and 304 seconds respectively (exceeding the 300-second minimum requirement). "
        "Witness Test Record WT-0629-01 Rev 0 was signed unconditionally with a PASS disposition by M. Halbrook, P.E., and S. Rennick, with zero open punch-list items."
    )

    add_heading_2("4.5 Revenue Metering Installation & Communications")
    add_para(
        "Under Tariff Section 12.4 and DIS-01 Section 6.4, primary revenue metering must be installed, calibrated, and operational prior to commercial parallel operation. "
        "On July 8, 2025, Alleniom Metering Department personnel installed primary bidirectional solid-state revenue meter RM-0629 at utility pole 2400-N. "
        "Instrument transformers (CTs and PTs) were tested for ratio, polarity, and burden, and metrology registers for both delivered (grid-to-customer) and received (customer-to-grid) active and reactive energy were verified. "
        "Cellular wireless communications between meter RM-0629 and the Company's automated meter reading (AMR/AMI) head-end system were confirmed active and polling without errors."
    )

    add_heading_2("4.6 SCADA Telemetry, Auxiliary Power & UPS Backup Validation")
    add_para(
        "In compliance with Telemetry & Communications Standard TCS-02 and DIS-01 Section 6.3, Category 2 DER facilities (500 kW to 1,000 kW ac) require continuous utility telemetry. "
        "The pole-mounted utility RTU enclosure housing a Norstead NPC-38 DNP3 slave RTU was connected to auxiliary station power panel PP-1 via a dedicated 20 A branch circuit fed from 15 kVA dry-type transformer TX-1. "
        "Uninterruptible backup power is provided by a Corvane OL-1500R 1.5 kVA on-line double-conversion UPS. "
        "On July 8, 2025, battery backup runtime was verified under simulated AC power loss: the UPS supported the 135 VA total station secondary load for 5.5 hours continuously before reaching low-battery alarm, comfortably exceeding the 4.0-hour mandatory ride-through requirement in TCS-02 Section 3.4 by 37.5%. "
        "Point-to-point telemetry data validation was completed and formally accepted on July 8, 2025, by Marcus Deele, SCADA/EMS Engineering, and confirmed active at the SOC dispatch console by Shift Supervisor Lena Kovalchuk."
    )

    add_heading_2("4.7 Financial Ledger & Interconnection Queue Review")
    add_para(
        "An audit of Alleniom Construction Work Order Payment Ledger WO-44812 confirms that Corwyn Realty Partners has remitted all required milestone payments for engineering review, system impact modeling, witness testing, and Company interconnection facilities construction. "
        "The ledger reflects total billed charges of $68,450.00 and total customer remittances of $68,450.00, resulting in an outstanding balance of exactly $0.00 with zero billing disputes or payment arrears under Tariff Section 12.5. "
        "Furthermore, review of the active corporate interconnection tracking registries as of July 14, 2025, confirms that docket PXA-2023-0629 is properly categorized as 'commissioning' in Active Queue Report 2025-07-14 and is NOT listed on the SOC PTO Hold Log, the Abnormality Hold List, the Standards Conflict Hold List, or the Completed Sites Awaiting Equipment registry."
    )

    add_heading_2("4.8 Master Commissioning Checklist Execution")
    add_para(
        "All preparatory technical verification items, safety certifications, and documentation submittals were compiled into the Master DER Commissioning Checklist (Form CX-CW-01 Rev 2). "
        "On July 14, 2025, Commissioning Coordinator S. Rennick completed the final review, signed, and formally closed the checklist, certifying that every prerequisite for commercial operation has been satisfied."
    )

    # -------------------------------------------------------------
    # 5.0 EVALUATION OF POTENTIAL RECORD OBSTACLES
    # -------------------------------------------------------------
    add_heading_1("5.0 Evaluation of Potential Record Obstacles & Deficiencies")
    add_para(
        "To provide Lena Kovalchuk and the System Operations Center with an unimpeachable basis for action, the DER Program Office conducted a targeted review of every common issue, hold condition, and regulatory impediment that frequently delays commercial energization on the Alleniom distribution system. "
        "Each potential obstacle was evaluated against the physical, contractual, and operational record of Corwyn Office Complex PV as of July 14, 2025. "
        "The definitive findings are set forth in Table 3."
    )

    # Table 3: Deficiencies Audit
    t3 = doc.add_table(rows=9, cols=3)
    t3.alignment = WD_TABLE_ALIGNMENT.CENTER
    t3.autofit = False
    t3.columns[0].width = Inches(2.0)
    t3.columns[1].width = Inches(3.2)
    t3.columns[2].width = Inches(1.3)
    set_table_borders(t3)

    t3_headers = ["Potential Impediment Category", "Record Audit Finding & Evidence (Docket PXA-2023-0629)", "Impediment Status"]
    for j, h in enumerate(t3_headers):
        cell = t3.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    t3_data = [
        ("Unexecuted or Amended Interconnection Agreement", "ISA executed in full on 09/12/2024 by Dana Whitcomb and 09/10/2024 by Nadia Ferreira-Holt. Matches 700 kW ac as-built capacity. Zero pending amendments.", "NONE (Clear)"),
        ("Outstanding AHJ Electrical Permit or Inspection Deficiencies", "City of Wrenford Electrical Permit WEP-25-0317 final inspection passed 07/02/2025. Unconditional Certificate of Final Approval issued by Dolores Achebe.", "NONE (Clear)"),
        ("Equipment Certification or CEL Non-Compliance", "Vexlar VX-140C inverters fully listed on CEL-2025-Q2 (Row 18). Conformance Certificate VX-CC-25-0522 verifies UL 1741-SB and IEEE 1547-2018 compliance.", "NONE (Clear)"),
        ("Failed Witness Testing or Open Punch-List Items", "Formal witness test WT-0629-01 completed 07/08/2025 with unconditional PASS. Anti-islanding cleared in 0.41s (limit 2.0s). Zero open punch-list items.", "NONE (Clear)"),
        ("Telemetry Outage or Unvalidated SCADA Signals", "Norstead NPC-38 RTU fully commissioned. Point-to-point accepted 07/08/2025 by Marcus Deele. Live telemetry active and confirmed at SOC dispatch console.", "NONE (Clear)"),
        ("Uninterruptible Power Supply (UPS) Battery Runtime", "Corvane OL-1500R UPS tested under load on 07/08/2025; achieved 5.5 hours backup runtime (37.5% above the 4.0-hour requirement in TCS-02 §3.4).", "NONE (Clear)"),
        ("Outstanding Construction Invoices or Tariff Non-Payment", "Work Order WO-44812 ledger balance is $0.00. All milestone billings paid in full by Corwyn Realty Partners. Zero billing disputes or financial holds.", "NONE (Clear)"),
        ("Regulatory, Abnormality, or Operational Hold Registries", "Audited against SOC PTO Hold Log, Abnormality Hold List, Standards Conflict Hold List, and Equipment Waitlist as of 07/14/2025. Docket is not listed.", "NONE (Clear)")
    ]

    for i, row in enumerate(t3_data):
        for j, val in enumerate(row):
            cell = t3.cell(i+1, j)
            bg = HEX_LIGHT_BG if i % 2 == 1 else HEX_WHITE
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            r.font.name = 'Calibri'
            r.font.size = Pt(8.5)
            if j == 0:
                r.bold = True
                r.font.color.rgb = CHARCOAL
            elif j == 2:
                r.bold = True
                r.font.color.rgb = DARK_GREEN
            else:
                r.font.color.rgb = CHARCOAL

    set_table_row_properties(t3)
    add_para("", space_after=6)

    add_para(
        "Conclusion Regarding Impediments: There are no outstanding deficiencies, unfulfilled conditions precedent, missing documentation, or technical defects on the record. "
        "Nothing on the record stands in the way of issuing Permission to Operate on August 4, 2025. "
        "Neither the Interconnection Customer (Corwyn Realty Partners) nor Alleniom Utilities has any remedial action, physical modification, or administrative correction to settle prior to commercial energization."
    )

    # -------------------------------------------------------------
    # 6.0 PRE-PTO OPERATIONAL SETTLEMENT & CUTOVER ACTION PLAN
    # -------------------------------------------------------------
    add_heading_1("6.0 Pre-PTO Operational Settlement & Cutover Action Plan")
    add_para(
        "Because all substantive engineering prerequisites are 100% satisfied, the remaining activities between July 14, 2025, and August 4, 2025, are strictly routine operational cutover procedures and real-time switching coordination. "
        "These actions are standard operating protocol for the day of commercial energization and can be executed smoothly before and on August 4, 2025. "
        "Table 4 establishes the division of responsibilities, operational tasks, and feasibility timelines."
    )

    # Table 4: Action Items Matrix
    t4 = doc.add_table(rows=7, cols=5)
    t4.alignment = WD_TABLE_ALIGNMENT.CENTER
    t4.autofit = False
    t4.columns[0].width = Inches(2.2)
    t4.columns[1].width = Inches(1.3)
    t4.columns[2].width = Inches(1.1)
    t4.columns[3].width = Inches(1.1)
    t4.columns[4].width = Inches(0.8)
    set_table_borders(t4)

    t4_headers = ["Action Item & Operational Task", "Responsible Entity / Personnel", "Governing Rule", "Execution Window", "Feasible by 08/04?"]
    for j, h in enumerate(t4_headers):
        cell = t4.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.0)
        r.font.color.rgb = RGBColor(255, 255, 255)

    t4_data = [
        ("Real-Time SCADA Telemetry Health Check: Verify live telemetry polling (kW, kVAR, V, I, freq, recloser status) at SOC console prior to switching order release.",
         "System Operations Center (Lena Kovalchuk / Shift Operator)", "TCS-02 §5(c); DIS-01 §6.3", "Morning of 08/04/2025 (07:00–08:30)", "YES (Routine)"),
        ("Formal Written PTO Issuance: Generate, sign, and transmit official Permission to Operate authorization letter to Corwyn Realty Partners.",
         "System Operations Center (Lena Kovalchuk / SOC Supervisor)", "Tariff §12.2; ISA Art. 6.2", "August 4, 2025 (08:30–09:00)", "YES (Routine)"),
        ("Distribution Switching Order Issuance: Issue formal switching order DO-2025-XXXX directing field crew / SCADA close of POI recloser on feeder ALN-072.",
         "System Operations Center (Distribution Dispatch)", "Alleniom Switching Rules; DPS-07 §6.3", "August 4, 2025 (09:00–09:30)", "YES (Routine)"),
        ("Designated Operating Representative Standby: Designate qualified operating personnel on site at 2400 Corwyn Parkway with direct telephone contact to SOC.",
         "Corwyn Realty Partners / Brantley Electric (K. Osei)", "ISA Art. 8.1 & 13.1", "August 4, 2025 (08:30–12:00)", "YES (Routine)"),
        ("Parallel Cutover & Switch Alignment: In coordination with SOC, close switch PSW-1, SWBD-PV main, and sequentially close AD-C1–C5; observe 300s enter delay.",
         "Brantley Electric Company (Lead Electrician K. Osei)", "DIS-01 §6.5; IEEE 1547-2018", "August 4, 2025 (09:30–11:00)", "YES (Routine)"),
        ("Interconnection Queue & Dossier Close-Out: Update docket PXA-2023-0629 status to 'in-service' and archive complete engineering dossier in corporate records.",
         "DER Program Office (Meera Vellanki / S. Rennick)", "Tariff §12.6; APUC Retention Rules", "August 4–08, 2025 (Post-Cutover)", "YES (Routine)")
    ]

    for i, row in enumerate(t4_data):
        for j, val in enumerate(row):
            cell = t4.cell(i+1, j)
            bg = HEX_LIGHT_BG if i % 2 == 1 else HEX_WHITE
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            r.font.name = 'Calibri'
            r.font.size = Pt(8.0)
            if j == 0:
                r.bold = True
                r.font.color.rgb = CHARCOAL
            elif j == 4:
                r.bold = True
                r.font.color.rgb = DARK_GREEN
            else:
                r.font.color.rgb = CHARCOAL

    set_table_row_properties(t4)
    add_para("", space_after=6)

    # Narrative expansions for Section 6
    add_heading_2("6.1 System Operations Center (SOC) Operational Tasks")
    add_para(
        "1. Real-Time Telemetry Audit (08/04/2025, 07:00–08:30): Prior to issuing switching orders, the SOC shift operator must visually confirm on the EMS distribution display that active telemetry points from Norstead RTU NPC-38 (feeder ALN-072, Pole 2400-N) are healthy, unflagged, and reporting valid analog data (bus voltages, zero generation current, recloser status open, DC battery charger normal).\n"
        "2. Formal Written PTO Letter (08/04/2025, 08:30–09:00): Lena Kovalchuk or her designee will execute the formal Permission to Operate notice and transmit it via electronic mail to Nadia Ferreira-Holt (nferreira@corwynrealty.com), with copies to the DER Program Office and Brantley Electric Company.\n"
        "3. Switching Coordination (08/04/2025, 09:00–09:30): SOC dispatch will generate Distribution Switching Order DO-2025-XXXX to close the Company POI recloser, establishing medium-voltage potential at customer switch PSW-1."
    )

    add_heading_2("6.2 Interconnection Customer (Corwyn Realty Partners) Responsibilities")
    add_para(
        "1. Designated Operating Representative: In accordance with ISA Article 8.1, Corwyn Realty Partners must ensure that its authorized operating representative (desk phone: 612-555-0827) and licensed electrical contractor Brantley Electric Company (K. Osei, EC-12306) are present on site or immediately reachable by telephone during energization.\n"
        "2. Customer Switch Alignment: Under SOC direction, Brantley Electric will verify correct phase rotation, close medium-voltage disconnect PSW-1, close main breaker SWBD-PV, and sequentially close AC disconnects AD-C1 through AD-C5. Inverters must be monitored to ensure they observe their mandatory 300-second enter-service reconnection delay before exporting power."
    )

    add_heading_2("6.3 DER Program Office Administrative Close-Out")
    add_para(
        "1. Interconnection Queue Transition: Upon notification from SOC of completed cutover and stable parallel operation, Interconnection Studies Manager Meera Vellanki will update docket PXA-2023-0629 in the Active Queue Report from \"commissioning\" to \"in-service / operational\".\n"
        "2. Master Dossier Archival: Commissioning Coordinator S. Rennick will assemble the final project dossier—comprising executed ISA-Corwyn-Office-Complex, Wrenford Final Approval WEP-25-0317, Vexlar Conformance Certificate VX-CC-25-0522, Witness Test Record WT-0629-01, Master Checklist CX-CW-01 Rev 2, and the issued PTO letter—into permanent corporate archives in accordance with APUC record retention rules."
    )

    # -------------------------------------------------------------
    # 7.0 PROFESSIONAL ENGINEER SIGN-OFF & ATTESTATION
    # -------------------------------------------------------------
    doc.add_page_break()
    add_heading_1("7.0 Professional Engineer Sign-Off & Attestation")
    add_para(
        "I have reviewed the complete engineering, commissioning, contractual, municipal, and testing record for the Corwyn Office Complex PV installation (Application PXA-2023-0629, Feeder ALN-072) as it stands on July 14, 2025. "
        "Based upon this review and in accordance with accepted professional engineering standards and Alleniom Utilities operating rules, I hereby certify that the facility has satisfied all prerequisites for parallel operation. "
        "Permission to Operate may issue on August 4, 2025, as requested by the interconnection customer, subject to the real-time operational protocols set forth herein."
    )

    add_para("", space_after=12)

    # Signature Block Table
    sig_table = doc.add_table(rows=1, cols=2)
    sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_table.autofit = False
    sig_table.columns[0].width = Inches(3.5)
    sig_table.columns[1].width = Inches(3.0)

    cell_sig = sig_table.cell(0, 0)
    p_sig = cell_sig.paragraphs[0]
    p_sig.paragraph_format.space_before = Pt(2)
    p_sig.paragraph_format.space_after = Pt(2)
    p_sig.paragraph_format.line_spacing = 1.15

    r = p_sig.add_run("REVIEWING ENGINEER ATTESTATION:\n\n")
    r.bold = True
    r.font.name = 'Calibri'
    r.font.size = Pt(10)
    r.font.color.rgb = NAVY

    r = p_sig.add_run("/s/ Reviewing Engineer, P.E.\n")
    r.bold = True
    r.italic = True
    r.font.name = 'Calibri'
    r.font.size = Pt(12)
    r.font.color.rgb = CHARCOAL

    r = p_sig.add_run("Reviewing Engineer, P.E.\n"
                     "DER Program Office, Alleniom Utilities\n"
                     "State of Alleron Professional Engineer License #PE-04182\n"
                     "Date: July 14, 2025\n"
                     "Email: der-program-office@alleniom.com")
    r.font.name = 'Calibri'
    r.font.size = Pt(9.5)
    r.font.color.rgb = CHARCOAL

    cell_seal = sig_table.cell(0, 1)
    set_cell_background(cell_seal, "F7F9FB")
    set_cell_margins(cell_seal, top=80, bottom=80, left=100, right=100)
    tcPr = cell_seal._element.get_or_add_tcPr()
    borders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:left w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/><w:top w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/><w:right w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/><w:bottom w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/></w:tcBorders>')
    tcPr.append(borders)

    p_seal = cell_seal.paragraphs[0]
    p_seal.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_seal.paragraph_format.space_before = Pt(4)
    p_seal.paragraph_format.space_after = Pt(4)
    r_seal = p_seal.add_run("[ PROFESSIONAL ENGINEER SEAL ]\nSTATE OF ALLERON\nLICENSED PROFESSIONAL ENGINEER\nLICENSE NO. PE-04182\nRECORD DATE: 07/14/2025")
    r_seal.bold = True
    r_seal.font.name = 'Calibri'
    r_seal.font.size = Pt(8.5)
    r_seal.font.color.rgb = SLATE

    set_table_row_properties(sig_table)

    doc.save('/filesystem/Corwyn_PTO_Memo.docx')
    print("Memo successfully generated and saved to /filesystem/Corwyn_PTO_Memo.docx")

if __name__ == '__main__':
    create_document()
