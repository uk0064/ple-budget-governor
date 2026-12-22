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

    def add_para(text="", space_before=0, space_after=6, line_spacing=1.15, bold=False, italic=False, font_size=11, color_rgb=CHARCOAL, align=WD_ALIGN_PARAGRAPH.LEFT):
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
        "Permission to Operate (PTO) CAN ISSUE on August 4, 2025, for Corwyn Office Complex PV (Application PXA-2023-0629, Feeder ALN-072), as requested by Corwyn Realty Partners. "
        "An exhaustive audit of the project record as of July 14, 2025, confirms that every technical, contractual, permitting, testing, and operational condition precedent under the governing Interconnection Service Agreement (ISA), APUC-filed Interconnection Tariff §12, DER Interconnection Standard DIS-01 Rev 4, Distribution Protection Standard DPS-07 Rev 2, Telemetry & Communications Standard TCS-02, and Witness Test & Waiver Procedure ENG-PRC-014 Rev 3 has been fully satisfied. "
        "There are no outstanding deficiencies, unfulfilled conditions, or non-conformances on the record within the DER Program Office's jurisdiction standing in the way of PTO.",
        bold_prefix="DETERMINATION SUMMARY: "
    )

    p = add_para(
        "Lena Kovalchuk in the System Operations Center (SOC) requested an engineering determination from the DER Program Office as to whether anything on the record stands in the way of issuing Permission to Operate on August 4, 2025—the commercial energization date requested by the interconnection customer, Corwyn Realty Partners. SOC will issue or hold PTO on the strength of this memorandum. "
        "Based upon the complete record as it stands on July 14, 2025, the DER Program Office advises that the facility is fully qualified and that Permission to Operate may proceed for issuance on August 4, 2025, subject only to standard day-of-cutover operational switching and telemetry verification protocols detailed herein."
    )

    # -------------------------------------------------------------
    # 2.0 MATTERS UNDER SEPARATE REVIEW (CARVE-OUTS)
    # -------------------------------------------------------------
    add_heading_1("2.0 Express Scope Exclusions (Matters Under Separate Review)")
    add_para(
        "By executive directive and program guidelines, four specific matters are under separate engineering review and are outside the scope of this memorandum. These matters are administered by specialized departments and their official records are maintained independently of the DER Program Office baseline:"
    )

    exclusions = [
        ("1. Company RTU & POI Recloser Installation & Testing: ", "The physical mounting, wiring, power supplies, internal device configuration, and field commissioning tests of Alleniom Utilities' Remote Terminal Unit (RTU) and Point of Interconnection (POI) pole-mounted recloser at the site are administered exclusively by SCADA/EMS Engineering (M. Deele) and Distribution Protection Engineering. These utility assets were installed and accepted under Company Work Order WO-44812."),
        ("2. POI Recloser Settings & Protection Coordination Study: ", "The protection settings implemented on the Company's POI recloser and the distribution protection coordination study justifying those settings were developed, issued, and verified exclusively by Distribution Protection Engineering, which maintains those engineering calculations outside DER Program Office project files."),
        ("3. Site Queue Position Accounting: ", "The formal queue seniority and docket administration for PXA-2023-0629 are tracked and governed independently by Interconnection Studies Manager Meera Vellanki under the weekly published queue reports."),
        ("4. System Impact Study & Interconnection Conditions: ", "The System Impact Study (SIS), technical mitigation requirements, and system capacity determinations for Feeder ALN-072 were executed and are maintained by Ivo Grantham's DER Planning Group outside these program files.")
    ]

    for title, desc in exclusions:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        r1 = p.add_run(title)
        r1.bold = True
        r1.font.name = 'Calibri'
        r1.font.size = Pt(10.5)
        r1.font.color.rgb = NAVY
        r2 = p.add_run(desc)
        r2.font.name = 'Calibri'
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = CHARCOAL

    add_para(
        "Nothing else is under separate review. All other technical submittals, equipment certifications, municipal approvals, on-site witness testing, revenue metering, auxiliary ride-through validation, and tariff compliance records fall squarely within this evaluation.",
        italic=True, space_after=8
    )

    # -------------------------------------------------------------
    # 3.0 FACILITY & INTERCONNECTION OVERVIEW
    # -------------------------------------------------------------
    add_heading_1("3.0 Facility Description & Technical Characteristics")
    add_para(
        "The Corwyn Office Complex PV generation facility is a commercial small-scale distributed energy resource (DER) falling within Category 2 (500 kW – 1,000 kW ac) under Alleniom Interconnection Standard DIS-01 Rev 4. A comprehensive summary of project engineering parameters is provided below:"
    )

    # Table of Facility Characteristics
    tech_table = doc.add_table(rows=12, cols=2)
    tech_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tech_table.autofit = False
    tech_table.columns[0].width = Inches(2.2)
    tech_table.columns[1].width = Inches(4.3)
    set_table_borders(tech_table)

    tech_data = [
        ("Project Docket / ID:", "PXA-2023-0629 (Interconnection Queue Docket; Filed 07/11/2023)"),
        ("Interconnection Customer:", "Corwyn Realty Partners (2400 Corwyn Parkway, Wrenford, Alleron 04WR)\nAuthorized Official: Nadia Ferreira-Holt, Director of Property Operations\nProperty Management Operations Desk: (612) 555-0827"),
        ("Electrical Contractor / Agent:", "Brantley Electric Company (Alleron Lic. #EC-12306; Engineer: K. Osei)"),
        ("Feeder & Substation:", "Feeder ALN-072 (13.2 kV three-phase radial distribution), Halston Substation"),
        ("Point of Interconnection (POI):", "Company utility pole in north parking lot at 2400 Corwyn Parkway (coincident with Point of Common Coupling, PCC, per ISA Art. 2.2)"),
        ("Maximum Export Capacity:", "700 kW (ac) three-phase at 13.2 kV POI (ISA Art. 2.4)"),
        ("Photovoltaic Arrays:", "Five (5) commercial parking canopies (Canopies C1–C5), total 841.5 kW dc nameplate.\n18 strings of 17 Ardenne AM-550 (550 W) modules per canopy (168.3 kW dc/canopy).\nArray DC/AC ratio: 1.20. Module-level rapid shutdown compliant with NEC 690.12."),
        ("Inverter Fleet (Generating Units):", "Five (5) Vexlar VX-140C utility-interactive inverters (140 kW ac, 480 V, 3-phase, 60 Hz, rated 168 A ac each; INV-C1 to INV-C5). Total nameplate: 700 kW ac.\nFirmware Family: 4.2 (installed build 4.2.7 on all units).\nSerials: VX140C-25-03311 (C1), -03312 (C2), -03315 (C3), -03318 (C4), -03320 (C5)."),
        ("AC Collection & Switchboard:", "Five disconnect switches AD-C1 to AD-C5 (480 V, 3P, 400 A frame / 225 A fuse, visible-break, padlockable). Main Switchboard SWBD-PV: 480Y/277 V, 3-phase, 4-wire, NEMA 3R, 1,200 A bus, 1,200 A main breaker, five 225 A branch breakers, 35 kA interrupting rating."),
        ("Step-Up Transformer (T-1):", "750 kVA pad-mounted, liquid-filled transformer, 13.2 kV grounded wye primary to 480Y/277 V secondary, impedance 5.75% (primary FLA 32.8 A; secondary FLA 902 A)."),
        ("Medium-Voltage Primary Switch:", "PSW-1: 15 kV, 200 A pad-mounted load-break disconnect switch with 65E current-limiting fuses, visible break, padlockable, located adjacent to T-1."),
        ("Auxiliary Power & SCADA UPS:", "Transformer TX-1 (15 kVA, 480 V to 120/240 V) feeding Panel PP-1. Dedicated 20 A branch (Circuit 1) powers POI RTU enclosure via Corvane OL-1500R 1.5 kVA online double-conversion UPS, delivering 5.5 hours backup ride-through.")
    ]

    for idx, (param, val) in enumerate(tech_data):
        c0 = tech_table.cell(idx, 0)
        c1 = tech_table.cell(idx, 1)
        set_cell_background(c0, "F7F9FB")
        set_cell_margins(c0, top=50, bottom=50, left=80, right=80)
        set_cell_margins(c1, top=50, bottom=50, left=80, right=80)
        
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(1)
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(param)
        r0.bold = True
        r0.font.name = 'Calibri'
        r0.font.size = Pt(9.5)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run(val)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(9.5)
        r1.font.color.rgb = CHARCOAL

    add_para("", space_after=8)

    # -------------------------------------------------------------
    # 4.0 AUDIT OF THE RECORD AS OF JULY 14, 2025
    # -------------------------------------------------------------
    add_heading_1("4.0 Comprehensive Audit of the Record as of July 14, 2025")
    add_para(
        "A rigorous, systematic audit of all program records, contractual archives, municipal filings, engineering test records, and operational logs was conducted as of the July 14, 2025 program baseline. Every prerequisite mandated by the APUC Interconnection Tariff, Company engineering standards, and the Interconnection Agreement was verified:"
    )

    # Audit Matrix Table
    audit_table = doc.add_table(rows=9, cols=4)
    audit_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    audit_table.autofit = False
    audit_table.columns[0].width = Inches(1.5)
    audit_table.columns[1].width = Inches(1.4)
    audit_table.columns[2].width = Inches(2.6)
    audit_table.columns[3].width = Inches(1.0)
    set_table_borders(audit_table)

    audit_headers = ["Audit Domain", "Governing Rule / Standard", "Record Document & Evidence Verified", "Status"]
    for j, h in enumerate(audit_headers):
        cell = audit_table.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    audit_rows = [
        ("1. Interconnection Agreement", "Tariff §12.3;\nISA Article 6.2", "ISA-Corwyn-Office-Complex executed 09/12/2024 by VP Dana Whitcomb (Alleniom) & Nadia Ferreira-Holt (Customer). Scope unchanged (Tariff §12.6).", "SATISFIED"),
        ("2. AHJ Permitting & Inspection", "Tariff §12.2(d);\nDIS-01 §4.3", "City of Wrenford Electrical Permit WEP-25-0317; Certificate of Final Approval issued 07/02/2025 by Chief Inspector D. Achebe without exceptions.", "SATISFIED"),
        ("3. Equipment Certification", "DIS-01 §5.1;\nCEL-2025-Q2", "Vexlar VX-140C listed on CEL-2025-Q2 (Inverters row 18). Cert of Conformance VX-CC-25-0522 confirms UL 1741-SB & IEEE 1547-2018 Cat III/B.", "SATISFIED"),
        ("4. Witness Testing & Waiver", "ENG-PRC-014 Rev 3;\nDIS-01 §6.2", "Witness test required under §4.1 (SWBD-PV breakers). Test conducted 07/08/2025 under DO-2025-0677. Record WT-0629-01 executed with PASS.", "SATISFIED"),
        ("5. Revenue Metering", "Tariff §12.2(e);\nDIS-01 §8.1", "Bidirectional revenue meter RM-0629 installed, tested, and communicating registers verified by Alleniom Metering on 07/08/2025.", "SATISFIED"),
        ("6. Telemetry & Communications", "TCS-02 §3.4, §4;\nISA Article 6.2(b)", "Station auxiliary PP-1 Circuit 1 backed by 1.5 kVA UPS (5.5 hrs runtime vs. 4.0 hr req). Point-to-point accepted; telemetry live at SOC console.", "SATISFIED"),
        ("7. Hold Log & Ledger Verification", "Tariff §12.5;\nDER-EQP-SOC-PTOH", "Construction WO-44812 ledger balance is $0.00 (paid in full). Site is NOT on SOC PTO-Hold Log or Equipment Shortage Roster.", "SATISFIED"),
        ("8. Commissioning Checklist", "CX-CW-01 Rev 2;\nDIS-01 §6.4", "Master Commissioning Checklist fully executed, signed, and closed by Commissioning Coordinator S. Rennick on 07/14/2025.", "SATISFIED")
    ]

    for i, (col0, col1, col2, col3) in enumerate(audit_rows):
        r_idx = i + 1
        c0 = audit_table.cell(r_idx, 0)
        c1 = audit_table.cell(r_idx, 1)
        c2 = audit_table.cell(r_idx, 2)
        c3 = audit_table.cell(r_idx, 3)

        bg = "FFFFFF" if i % 2 == 0 else "F7F9FB"
        for c in (c0, c1, c2, c3):
            set_cell_background(c, bg)
            set_cell_margins(c, top=50, bottom=50, left=80, right=80)

        p0 = c0.paragraphs[0]
        r0 = p0.add_run(col0)
        r0.bold = True
        r0.font.name = 'Calibri'
        r0.font.size = Pt(9)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        r1 = p1.add_run(col1)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(8.5)
        r1.font.color.rgb = CHARCOAL

        p2 = c2.paragraphs[0]
        r2 = p2.add_run(col2)
        r2.font.name = 'Calibri'
        r2.font.size = Pt(8.5)
        r2.font.color.rgb = CHARCOAL

        p3 = c3.paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(col3)
        r3.bold = True
        r3.font.name = 'Calibri'
        r3.font.size = Pt(9)
        r3.font.color.rgb = DARK_GREEN

    add_para("", space_after=8)

    # Detailed subsections for each audit domain
    add_heading_2("4.1 Interconnection Service Agreement & Tariff Status")
    add_para(
        "Interconnection Service Agreement ISA-Corwyn-Office-Complex was executed in full on September 12, 2024, by Dana Whitcomb, Vice President of Distribution Operations, on behalf of Alleniom Utilities, and on September 10, 2024, by Nadia Ferreira-Holt, Director of Property Operations, for Corwyn Realty Partners. "
        "The agreement specifies an aggregate nameplate and maximum export capacity of 700 kW (ac) at 13.2 kV three-phase on Feeder ALN-072. "
        "A comparison of the as-built documentation against the executed agreement verifies that no modifications to generation capacity, inverter complement, transformer rating, or point of interconnection have occurred. The project complies fully with APUC Interconnection Tariff §12.6 and DIS-01 §7 regarding project consistency."
    )

    add_heading_2("4.2 Authority Having Jurisdiction (AHJ) Permitting & Final Approval")
    add_para(
        "The Authority Having Jurisdiction (AHJ) is the City of Wrenford Department of Inspections. Electrical Permit WEP-25-0317 was issued on May 27, 2025, covering the 700 kW ac solar canopy installation, 5 inverters, switchboard SWBD-PV, transformer T-1, and associated balance-of-system electrical infrastructure. "
        "The Wrenford inspection log confirms that all required intermediate milestones were inspected and passed: Underground Conduit & Trenching (06/03/2025), Equipment Concrete Pads & Ground Ring (06/09/2025), Canopy Structural Rough-in & DC Feeder Wiring (06/16/2025), and Electrical Equipment Set & Secondary Terminations (06/23/2025). "
        "On July 2, 2025, Chief Electrical Inspector Dolores Achebe conducted the final inspection and issued the official Certificate of Final Approval for Permit WEP-25-0317. The certificate formally certifies that the installation complies with the 2023 National Electrical Code (NEC) and local municipal ordinances, expressly stating: "
        "\"The permitted work may be energized and operated in parallel with the utility on the utility's permission.\" This satisfies Tariff §12.2(d) and ISA Article 6.2(d) in full."
    )

    add_heading_2("4.3 Certified Equipment List (CEL) & Manufacturer Conformance")
    add_para(
        "Under Alleniom DER Interconnection Standard DIS-01 Rev 4 §5.1, all inverter units must appear on the Company's active Certified Equipment List. "
        "Audit of the governing edition, CEL-2025-Q2 (effective April 30, 2025), confirms that the Vexlar VX-140C inverter is actively listed on the Inverters schedule (row 18, effective listing date 09/16/2024, carried from prior edition). "
        "Furthermore, Certificate of Conformance VX-CC-25-0522, executed on May 22, 2025, by Ingrid Marsh, Quality Assurance Manager at Vexlar Energy Systems, is on file. It certifies that the VX-140C inverter family complies with UL 1741-SB (3rd Edition, Rev. 2021) and IEEE 1547-2018 under Category III abnormal operating performance and Category B normal performance, based on Certified Test Laboratory Report CTL-24-1187. "
        "On-site inspection during commissioning verified that all five units (INV-C1 through INV-C5) are running certified firmware family 4.2 (specifically build 4.2.7), satisfying all listing mandates."
    )

    add_heading_2("4.4 Witness Testing & Anti-Islanding Verification")
    add_para(
        "Governing procedure ENG-PRC-014 Rev 3 §4.1 sets forth the criteria for witness testing. While the Vexlar inverters are CEL-listed, the customer-owned switchboard SWBD-PV utilizes molded-case circuit breakers as protective interconnection elements which are not listed on the CEL. Under §4.1, an on-site witness test was therefore non-waivable and mandatory. "
        "The witness test was conducted on July 8, 2025 (08:10 to 15:35), pursuant to Distribution Operations switching order DO-2025-0677, with real-time observation by Lena Kovalchuk at the SOC. The test was conducted and attested by DER Field Engineer M. Halbrook, P.E. (Alleniom Badge AFE-1042), Commissioning Coordinator S. Rennick, and Brantley Electric engineer K. Osei. "
        "The official Witness Test Record (WT-0629-01 Rev 0) documents flawless performance across all parameters:"
    )

    # Bulleted list of witness test results
    wt_results = [
        ("Inverter Protection & Trip Thresholds: ", "Over-voltage (OV1 at 528 V / 1.0 s; OV2 at 576 V / 0.16 s), under-voltage (UV1 at 422 V / 2.0 s; UV2 at 240 V / 0.16 s), over-frequency (OF1 at 61.2 Hz / 300 s; OF2 at 62.0 Hz / 0.16 s), and under-frequency (UF1 at 58.5 Hz / 300 s; UF2 at 56.5 Hz / 0.16 s) thresholds were injected and verified within IEEE 1547.1 allowable tolerances across all five units (INV-C1 to INV-C5)."),
        ("Abnormal Ride-Through: ", "Category III voltage and frequency ride-through performance was confirmed without nuisance tripping."),
        ("Physical Disconnects: ", "Inverter isolation switches AD-C1 through AD-C5 and primary switch PSW-1 were verified for visible-break, mechanical operation, and padlocking functionality."),
        ("Facility Anti-Islanding Trip: ", "Under an intentional islanding test with the plant exporting 608 kW ac, the POI recloser was opened. In accordance with IEEE 1547-2018 (mandating trip within 2.0 seconds), all five inverters ceased energizing the island within 0.39 to 0.46 seconds (INV-C1: 0.42 s; INV-C2: 0.39 s; INV-C3: 0.46 s; INV-C4: 0.41 s; INV-C5: 0.44 s)."),
        ("Enter-Service Reconnection Delay: ", "Following restoration of primary utility voltage and frequency, all five inverters observed the mandatory 300-second enter-service delay, resuming generation and synchronizing smoothly between 301 and 304 seconds."),
        ("Final Disposition: ", "Witness Test Record WT-0629-01 was executed with an unconditional PASS. Zero open punch-list items or corrective action requests were generated.")
    ]

    for title, desc in wt_results:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(3)
        r1 = p.add_run(title)
        r1.bold = True
        r1.font.name = 'Calibri'
        r1.font.size = Pt(10)
        r1.font.color.rgb = NAVY
        r2 = p.add_run(desc)
        r2.font.name = 'Calibri'
        r2.font.size = Pt(10)
        r2.font.color.rgb = CHARCOAL

    add_heading_2("4.5 Revenue Metering Installation & Communications")
    add_para(
        "On July 8, 2025, Alleniom Metering Department technicians installed and commissioned primary bidirectional revenue meter RM-0629 at the 13.2 kV POI structure. "
        "Delivered and received active energy (kWh) and reactive energy (kVARh) registers were calibrated and tested against primary injection standards. "
        "Digital cellular communication between meter RM-0629 and the Alleniom Advanced Metering Infrastructure (AMI) head-end system was established and validated with 100% packet integrity, fulfilling Tariff §12.2(e) and DIS-01 §8.1."
    )

    add_heading_2("4.6 SCADA Telemetry, Auxiliary Power & UPS Backup Validation")
    add_para(
        "Under Telemetry & Communications Standard TCS-02 §3.4 and §4, Category 2 DER installations must provide dedicated auxiliary station power and battery backup capable of maintaining SCADA/RTU communications for a minimum of 4.0 hours following total AC grid loss. "
        "The Corwyn installation derives station power from 15 kVA auxiliary transformer TX-1 via distribution panel PP-1. Circuit 1 provides a dedicated 20 A branch feed to the POI pole-mounted RTU enclosure, backed by a Corvane OL-1500R 1.5 kVA online double-conversion UPS. "
        "At the measured total RTU and communication draw of 135 VA, the Corvane OL-1500R provides 5.5 hours of continuous runtime upon loss of AC input, exceeding the 4.0-hour TCS-02 standard by 37.5%. "
        "End-to-end and point-to-point SCADA validation was conducted with Marcus Deele (SCADA/EMS Engineering) on July 8, 2025. All required analog telemetry points (gross kW/kVAR, per-phase voltage and current, frequency, accumulated generation) and discrete status points (POI recloser status, switchboard breaker alarms, RTU AC fail alarm, UPS battery test alarm) were verified. "
        "Live telemetry at the SOC console was confirmed active and unflagged by Lena Kovalchuk on July 8, 2025."
    )

    add_heading_2("4.7 Financial Ledger & Interconnection Queue Review")
    add_para(
        "Compliance with financial conditions was audited against APUC Interconnection Tariff §12.5. A review of the Construction Work Order Payment Ledger (Work Order WO-44812) confirms that Corwyn Realty Partners has satisfied all engineering study fees, metering charges, and utility system construction invoices. The customer account has a zero dollar ($0.00) balance with no outstanding arrears or disputed charges. "
        "A cross-check of Company hold registries confirms that Corwyn Office Complex PV is NOT listed on the SOC PTO-Hold Log (DER-EQP-SOC-PTOH), is NOT listed on the Constrained Equipment Roster (Completed Sites Awaiting Equipment), and is NOT listed on the Interconnection On-Hold Queue Report. In the July 14, 2025 Active Queue Report, docket PXA-2023-0629 is correctly classified as \"commissioning\"."
    )

    add_heading_2("4.8 Master Commissioning Checklist Execution")
    add_para(
        "The Master Commissioning Checklist (CX-CW-01 Rev 2) compiles all engineering, construction, inspection, and testing sign-offs. "
        "On July 14, 2025, Commissioning Coordinator S. Rennick performed final verification of all checklist sections, including submittal of certified as-built single-line diagrams, manufacturer test reports, relay calibration sheets, AHJ final certificates, and field witness test records. Checklist CX-CW-01 was executed and closed without open items."
    )

    # -------------------------------------------------------------
    # 5.0 REVIEW OF RECORD OBSTACLES (DEFICIENCY ANALYSIS)
    # -------------------------------------------------------------
    add_heading_1("5.0 Evaluation of Potential Record Obstacles & Deficiencies")
    add_para(
        "To provide Lena Kovalchuk and the System Operations Center with complete operational assurance, the DER Program Office conducted a targeted review of every potential hold trigger recognized in Alleniom's interconnection backlog review directives. The findings are summarized below:"
    )

    # Deficiency Audit Table
    def_table = doc.add_table(rows=9, cols=3)
    def_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    def_table.autofit = False
    def_table.columns[0].width = Inches(2.2)
    def_table.columns[1].width = Inches(3.3)
    def_table.columns[2].width = Inches(1.0)
    set_table_borders(def_table)

    def_headers = ["Potential Impediment Category", "Record Audit Finding & Standard Basis", "Impediment?"]
    for j, h in enumerate(def_headers):
        cell = def_table.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=70, bottom=70, left=80, right=80)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    def_rows = [
        ("Equipment Certification Lapses", "Vexlar VX-140C actively listed on CEL-2025-Q2; Certificate of Conformance VX-CC-25-0522 valid and on file (DIS-01 §5.1).", "NONE"),
        ("Witness Testing Deficiencies", "Witness test fully executed 07/08/2025 (WT-0629-01 Rev 0); all trip, ride-through, and anti-islanding tests passed (ENG-PRC-014 §4.1).", "NONE"),
        ("Municipal Electrical Permitting", "City of Wrenford issued Final Certificate for Permit WEP-25-0317 on 07/02/2025; no open inspections or corrections (Tariff §12.2(d)).", "NONE"),
        ("SCADA & Telemetry Outages", "End-to-end telemetry validated 07/08/2025; live data verified at SOC console; no telemetry dropout or communication flags (TCS-02).", "NONE"),
        ("Station Power / UPS Backup", "Corvane OL-1500R UPS delivers 5.5 hours backup runtime, exceeding the 4.0-hour requirement in TCS-02 §3.4.", "NONE"),
        ("Financial Arrears or Non-Payment", "Construction Work Order WO-44812 ledger balance is $0.00; all customer financial obligations satisfied (Tariff §12.5).", "NONE"),
        ("Utility Supply Chain Backlogs", "RTU and POI recloser are physically installed, powered, and tested on site; site not on Completed Sites Awaiting Equipment roster.", "NONE"),
        ("Regulatory or Customer Disputes", "Site not subject to any APUC inquiry, formal dispute, customer escalation, or notice of withdrawal under Tariff §12.4.", "NONE")
    ]

    for i, (col0, col1, col2) in enumerate(def_rows):
        r_idx = i + 1
        c0 = def_table.cell(r_idx, 0)
        c1 = def_table.cell(r_idx, 1)
        c2 = def_table.cell(r_idx, 2)

        bg = "FFFFFF" if i % 2 == 0 else "F7F9FB"
        for c in (c0, c1, c2):
            set_cell_background(c, bg)
            set_cell_margins(c, top=50, bottom=50, left=80, right=80)

        p0 = c0.paragraphs[0]
        r0 = p0.add_run(col0)
        r0.bold = True
        r0.font.name = 'Calibri'
        r0.font.size = Pt(9)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        r1 = p1.add_run(col1)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(8.5)
        r1.font.color.rgb = CHARCOAL

        p2 = c2.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(col2)
        r2.bold = True
        r2.font.name = 'Calibri'
        r2.font.size = Pt(9)
        r2.font.color.rgb = DARK_GREEN

    add_para("", space_after=8)
    add_para(
        "CONCLUSION REGARDING RECORD OBSTACLES: There are zero impediments on the record. Every statutory, regulatory, engineering, and contractual requirement has been fulfilled in full. "
        "No corrective actions, technical redesigns, or customer punch-list remedies are required prior to issuing PTO.",
        bold=True, color_rgb=NAVY
    )

    # -------------------------------------------------------------
    # 6.0 PRE-PTO SETTLEMENT & CUTOVER PROTOCOL FOR 08/04/2025
    # -------------------------------------------------------------
    add_heading_1("6.0 Pre-PTO Operational Settlement & Cutover Action Plan")
    add_para(
        "While no substantive obstacles exist on the record, parallel energization of a 700 kW generation facility requires strict adherence to operational cutover protocols. "
        "The following operational actions must be settled immediately prior to and on August 4, 2025, to execute Permission to Operate and achieve safe initial parallel operation:"
    )

    # Action Items Table
    act_table = doc.add_table(rows=7, cols=4)
    act_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    act_table.autofit = False
    act_table.columns[0].width = Inches(1.8)
    act_table.columns[1].width = Inches(1.5)
    act_table.columns[2].width = Inches(2.2)
    act_table.columns[3].width = Inches(1.0)
    set_table_borders(act_table)

    act_headers = ["Action Item & Operational Task", "Responsible Party", "Standard / Governing Reference", "Feasible Before 08/04/2025?"]
    for j, h in enumerate(act_headers):
        cell = act_table.cell(0, j)
        set_cell_background(cell, HEX_NAVY)
        set_cell_margins(cell, top=70, bottom=70, left=80, right=80)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(h)
        r.bold = True
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    act_rows = [
        ("1. Real-Time Telemetry Quality Verification", "System Operations Center (Lena Kovalchuk / Operator)", "TCS-02 §5(c); ISA Art. 6.2(b)", "YES\n(Morning of 08/04/2025)"),
        ("2. Issue Written Permission to Operate Letter", "System Operations Center / DER Program Office", "Tariff §12.2; ISA Art. 6.2", "YES\n(Target: 08/04/2025)"),
        ("3. Execute Switching Order for First Parallel", "System Operations Center & Distribution Ops", "ISA Art. 6.3; DPS-07 §6.3", "YES\n(Scheduled 08/04/2025)"),
        ("4. Customer Site Switching Coordination", "Corwyn Realty Partners & Brantley Electric", "ISA Art. 8.1; DIS-01 §6.5", "YES\n(Scheduled 08/04/2025)"),
        ("5. Queue Docket Status Transition", "DER Program Office (M. Vellanki / S. Rennick)", "Active Queue Reporting Procedure", "YES\n(Immediately Post-Cutover)"),
        ("6. Dossier Archival & File Close-Out", "DER Program Office Interconnection Archive", "APUC Record Retention Rules", "YES\n(Following Energization)")
    ]

    for i, (col0, col1, col2, col3) in enumerate(act_rows):
        r_idx = i + 1
        c0 = act_table.cell(r_idx, 0)
        c1 = act_table.cell(r_idx, 1)
        c2 = act_table.cell(r_idx, 2)
        c3 = act_table.cell(r_idx, 3)

        bg = "FFFFFF" if i % 2 == 0 else "F7F9FB"
        for c in (c0, c1, c2, c3):
            set_cell_background(c, bg)
            set_cell_margins(c, top=50, bottom=50, left=80, right=80)

        p0 = c0.paragraphs[0]
        r0 = p0.add_run(col0)
        r0.bold = True
        r0.font.name = 'Calibri'
        r0.font.size = Pt(9)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        r1 = p1.add_run(col1)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(8.5)
        r1.font.color.rgb = CHARCOAL

        p2 = c2.paragraphs[0]
        r2 = p2.add_run(col2)
        r2.font.name = 'Calibri'
        r2.font.size = Pt(8.5)
        r2.font.color.rgb = CHARCOAL

        p3 = c3.paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(col3)
        r3.bold = True
        r3.font.name = 'Calibri'
        r3.font.size = Pt(8.5)
        r3.font.color.rgb = DARK_GREEN

    add_para("", space_after=8)

    # Detailed operational protocol narrative
    add_heading_2("6.1 System Operations Center (SOC) Operational Tasks")
    add_para(
        "1. Moment-of-Issuance Telemetry Quality Audit (TCS-02 §5(c)): Immediately prior to transmitting the written PTO authorization on the morning of August 4, 2025, the SOC shift supervisor or desk operator must perform a final verification of the Corwyn SCADA display. The operator must confirm that all required telemetry points—real power (kW), reactive power (kVAR), per-phase voltages (Va, Vb, Vc), per-phase currents (Ia, Ib, Ic), frequency (Hz), gross energy registers, and POI recloser status—are actively reporting with valid quality flags (unforced, non-stale, no communication timeout alarms). This verification can be completed within 5 minutes and is fully achievable on August 4, 2025.\n"
        "2. Formal Written PTO Notice: Once telemetry health is confirmed, SOC will issue the formal Alleniom Permission to Operate letter to Corwyn Realty Partners (addressed to Nadia Ferreira-Holt), copying the DER Program Office and City of Wrenford Department of Inspections.\n"
        "3. First Parallel Energization Supervision (ISA Art. 6.3 & DPS-07 §6.3): In coordination with Alleniom Distribution Operations, SOC will issue a formal switching order (e.g., DO-2025-XXXX) authorizing the closing of the POI recloser. SOC will actively observe initial power export, voltage regulation, and reactive power exchange to confirm stability and absence of abnormal feeder transients."
    )

    add_heading_2("6.2 Interconnection Customer (Corwyn Realty Partners) Responsibilities")
    add_para(
        "1. Operating Representative Standby (ISA Art. 8.1): Corwyn Realty Partners must ensure that its designated operating representative, Nadia Ferreira-Holt, and qualified electrical personnel from Brantley Electric Company are on site at 2400 Corwyn Parkway and available by telephone (612-555-0827) during the designated switching window on August 4, 2025.\n"
        "2. Site Switching Sequence & Alignment: Brantley Electric personnel must coordinate the sequential closing of customer disconnects with the SOC dispatcher: confirming primary switch PSW-1 is closed, closing main switchboard SWBD-PV, and sequentially closing individual inverter disconnects AD-C1 through AD-C5 to observe the programmed 300-second enter-service synchronization delay. This task is entirely routine, agreed upon, and fully achievable on August 4, 2025."
    )

    add_heading_2("6.3 DER Program Office Administrative Close-Out")
    add_para(
        "1. Interconnection Queue Transition: Upon notification from SOC of completed cutover and stable parallel operation, Interconnection Studies Manager Meera Vellanki will update docket PXA-2023-0629 in the Active Queue Report from \"commissioning\" to \"in-service / operational\".\n"
        "2. Master Dossier Archival: Commissioning Coordinator S. Rennick will assemble the final project dossier—comprising executed ISA-Corwyn-Office-Complex, Wrenford Final Approval WEP-25-0317, Vexlar Conformance Certificate VX-CC-25-0522, Witness Test Record WT-0629-01, Master Checklist CX-CW-01 Rev 2, and the issued PTO letter—into permanent corporate archives in accordance with APUC record retention rules."
    )

    # -------------------------------------------------------------
    # 7.0 PROFESSIONAL ENGINEER SIGN-OFF & ATTESTATION
    # -------------------------------------------------------------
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

    doc.save('/filesystem/Corwyn_PTO_Memo.docx')
    print("Memo successfully generated and saved to /filesystem/Corwyn_PTO_Memo.docx")

if __name__ == '__main__':
    create_document()
