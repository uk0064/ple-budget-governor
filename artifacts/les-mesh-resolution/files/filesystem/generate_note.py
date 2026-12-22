import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_color):
    """Sets background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Sets padding for a table cell (in twips: 20 twips = 1 pt)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
    """Sets subtle borders for a table."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def create_resolution_note():
    doc = docx.Document()

    # Page setup - 0.85 in margins matching firm style
    for sec in doc.sections:
        sec.top_margin = Inches(0.85)
        sec.bottom_margin = Inches(0.85)
        sec.left_margin = Inches(0.85)
        sec.right_margin = Inches(0.85)
        sec.page_width = Inches(8.5)
        sec.page_height = Inches(11.0)

    # Styles
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # Header / Running title
    p_run = doc.add_paragraph()
    r_run = p_run.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #48213   |   CFDME-2025-041 rev A")
    r_run.font.size = Pt(8.5)
    r_run.font.bold = True
    r_run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    p_run.paragraph_format.space_after = Pt(14)

    # Title
    p_title = doc.add_paragraph()
    r_title = p_title.add_run("MEMORANDUM — TECHNICAL RESOLUTION BASIS")
    r_title.font.size = Pt(14)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    p_title.paragraph_format.space_after = Pt(8)

    # Memo metadata table
    memo_table = doc.add_table(rows=6, cols=2)
    memo_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    memo_table.autofit = False

    meta_data = [
        ("TO:", "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)"),
        ("FROM:", "Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)"),
        ("DATE:", "October 9, 2025"),
        ("PROJECT:", "CFDME-2025-041 — Ocotillo WUI Wildfire, Phase 1"),
        ("SUBJECT:", "LES Resolution Basis for Phase 1 Report rev B — Closure of Peer-Review Item 4"),
        ("GOVERNING:", "QA Verification Standard rev 3 (§§5–6); Modeling Standards — Fire rev 4; Units SOP rev 2")
    ]

    for i, (label, val) in enumerate(meta_data):
        row = memo_table.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(1.2)
        c1.width = Inches(5.6)
        
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(2)
        p0.paragraph_format.space_before = Pt(2)
        r0 = p0.add_run(label)
        r0.font.bold = True
        r0.font.size = Pt(9.5)
        r0.font.color.rgb = RGBColor(0x00, 0x33, 0x66)

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(2)
        p1.paragraph_format.space_before = Pt(2)
        r1 = p1.add_run(val)
        r1.font.size = Pt(9.5)
        if i == 4:
            r1.font.bold = True

        set_cell_background(c0, "F2F5F8")
        set_cell_background(c1, "F8F9FA")
        set_cell_margins(c0, top=60, bottom=60, left=100, right=100)
        set_cell_margins(c1, top=60, bottom=60, left=100, right=100)

    set_table_borders(memo_table, color="B0C4DE", sz="6")

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # 1. Purpose & Executive Summary
    h1 = doc.add_paragraph()
    r = h1.add_run("1. Purpose & Executive Summary")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h1.paragraph_format.space_before = Pt(10)
    h1.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "This technical note addresses the open resolution-basis item (Item 4) on the peer-review checklist for "
        "CFDME-2025-041 (Phase 1 Report rev B). Reviewing Engineer Marguerite Falk, PE, has withheld sign-off on rev B "
        "pending closure of Item 4, which requires the LES resolution basis—specifically the plume resolution index "
        "(D*/dx) and the Pope resolved-TKE fraction—to be formally stated in the body of the Verification section "
        "rather than relegated to an appendix, in strict compliance with CFDME QA Verification Standard rev 3 §§5–6. "
        "Because no new simulation runs will be commissioned for this review, this note settles the technical resolution "
        "question entirely from data, case logs, and outputs already established on the firm's file server."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Key Findings Summary:\n"
        "• Plume Resolution Index: For the fine-grid result upon which Phase 1 Report rev B rests (background dx = 0.5 m, "
        "D* = 3.76 m), the plume resolution index lands at D*/dx = 7.52 (reported as 7.5). This falls squarely within the "
        "firm's mandatory band of 5 to 10 per QA Verification Standard rev 3 §5.1.\n"
        "• Dual Criteria Met: In addition to D*/dx = 7.52, the fine-grid solution achieves a Pope resolved-TKE fraction "
        "of 84% (0.84 >= 0.80), meeting both independent LES resolution criteria established under rev 3 §5.\n"
        "• Probe Location: The resolved-energy monitor was probed at the plume centerline at elevation z = 0.75 D* "
        "(2.82 m) above the fuel bed, which sits squarely inside the buoyancy-dominated core flow described by the index.\n"
        "• Ambient Site Conditions: The standard atmospheric values used to compute D* (rho_inf = 1.204 kg/m³, T_inf = 293.15 K) "
        "do not reflect the Avra Valley site's summer heat (35–42 °C) and elevation (~750 m). However, thermodynamic analysis "
        "demonstrates that site conditions actually increase D* to ~3.88 m and D*/dx to 7.76, strengthening resolution compliance.\n"
        "• Item Disposition: Item 4 cannot close in rev B as currently formatted because the metrics reside in Appendix C. "
        "However, Item 4 can be immediately settled and closed without rerunning any case by executing a targeted editorial "
        "revision: moving the D*/dx and Pope resolved-TKE metrics from Appendix C directly into Section 6 of the report body."
    )

    # 2. Plume Resolution Index, Cell Size, and Length Scale
    h2 = doc.add_paragraph()
    r = h2.add_run("2. Plume Resolution Index: Result of Record, Cell Size, and Length Scale")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "Phase 1 Report rev B Section 6.3 explicitly designates the Fine Grid as the reporting grid of record for all six "
        "SOW §3.1 wildfire cases. The numerical resolution metrics behind this reporting grid are fully documented in "
        "/Projects/CFDME-2025-041_Ocotillo_WUI/Case/verification/three_grid_study_outputs.txt and summarized in Report rev B Appendix C."
    )

    # Table of resolution parameters
    res_table = doc.add_table(rows=6, cols=3)
    res_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    res_table.autofit = False

    t_headers = ["Parameter / Metric", "Value & Units", "Technical Basis & Source"]
    for j, h_text in enumerate(t_headers):
        cell = res_table.rows[0].cells[j]
        p_h = cell.paragraphs[0]
        p_h.paragraph_format.space_before = Pt(3)
        p_h.paragraph_format.space_after = Pt(3)
        r_h = p_h.add_run(h_text)
        r_h.font.bold = True
        r_h.font.size = Pt(9.5)
        r_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)

    t_rows = [
        ("Design Fire Heat Release Rate, Q_dot", "30.1 MW (30,120 kW)", "scoping_memo_20251008 §5; 3.0 m front segment at Byram I = 10,040 kW/m"),
        ("Characteristic Plume Diameter, D*", "3.76 m", "Scoping memo §5.1 & three-grid outputs; D* = [Q_dot/(rho*cp*T*sqrt(g))]^(2/5)"),
        ("Fine-Grid Background Cell Size, dx", "0.5 m", "three_grid_study_outputs.txt (fine grid); log.snappyHexMesh_20251009.txt"),
        ("Plume Resolution Index, D*/dx", "7.52 (reported as 7.5)", "Evaluated as 3.76 m / 0.5 m = 7.52 on fine-grid background spacing"),
        ("Firm Acceptance Band", "5 to 10 (MET)", "CFDME_QA_Verification_Standard_rev3 §5.1; 7.52 lands in the middle of band")
    ]

    col_widths = [Inches(2.5), Inches(1.8), Inches(2.5)]
    for i, row_data in enumerate(t_rows):
        row = res_table.rows[i+1]
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            cell.width = col_widths[j]
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_before = Pt(2)
            p_c.paragraph_format.space_after = Pt(2)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(9.0)
            if j == 1:
                r_c.font.bold = True
            bg = "F2F5F8" if i % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)

    set_table_borders(res_table, color="B0C4DE", sz="4")
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    p = doc.add_paragraph()
    p.add_run(
        "Whether our band is met: YES. Per CFDME QA Verification Standard rev 3 §5.1, the plume resolution index D*/dx "
        "must fall within the band of 5 to 10. The reporting grid yields D*/dx = 7.52 (reported as 7.5 in Appendix C), "
        "which lands comfortably within the acceptable range (50% margin above the lower limit of 5, and 25% below the upper ceiling of 10). "
        "Furthermore, as noted in log.snappyHexMesh_20251009.txt, snappyHexMesh embeds two additional cell refinement levels inside "
        "the cylindrical fireRefinementZone surrounding the 3.0 m source, reducing local cell edge lengths to dx_local = 0.125 m near the fuel bed. "
        "Evaluating D*/dx against the background dx = 0.5 m is therefore conservative; the near-source flaming zone is resolved at D*/dx_local ≈ 30."
    )

    # 3. Acceptance Basis & Required Decisions
    h3 = doc.add_paragraph()
    r = h3.add_run("3. Resolution Acceptance Basis & Need for Reviewer Decisions")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h3.paragraph_format.space_before = Pt(10)
    h3.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "What our resolution acceptance rests on: Under CFDME QA Verification Standard rev 3 §5 ('LES Resolution Acceptance'), "
        "the firm accepts either of two quantitative instruments as sufficient evidence of adequate spatial resolution in reacting buoyant flows:\n"
        "1. Plume Resolution Index (§5.1): D*/dx must fall within the band 5 to 10.\n"
        "2. Pope Resolved-TKE Criterion (§5.2): The ratio of resolved turbulent kinetic energy to total turbulent kinetic energy "
        "(k_res / [k_res + k_sgs]) must be >= 0.80 (80%) evaluated on a time-average of a statistically converged solution window.\n"
        "Section 5 explicitly provides: 'Either criterion, met, is acceptable. Both are preferred and is the default expectation for "
        "deliverables prepared for authorities-having-jurisdiction or life-safety end use.' In the fine-grid solution of record, "
        "BOTH criteria are fully and simultaneously satisfied: D*/dx = 7.52 (within 5–10) and k_res / (k_res + k_sgs) = 0.84 (84% >= 80%)."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Does anything about that basis need a decision from Marguerite? NO substantive engineering or discretionary decision is required. "
        "Specifically:\n"
        "• No Technical Waiver Needed: Because the fine-grid solve satisfies both §5.1 and §5.2 simultaneously, the project does not "
        "invoke the §5 escape clause ('where a physical constraint prevents meeting either criterion... deliverable escalated to the Reviewing Engineer'). "
        "No engineering judgment waiver or relaxation of technical thresholds is requested.\n"
        "• No Discretionary Regime Call: Marguerite does not need to rule on whether a single-criterion or dual-criterion basis applies; "
        "even under the strictest standard for AHJ/life-safety submittals requiring both criteria, the simulation passes unconditionally.\n"
        "• Reviewer Action Limited to Standard Sign-off: The only action required from Marguerite under §7 is her mandatory peer-review duty: "
        "confirming that the numerical values (D*, dx, D*/dx, Pope fraction, probe location, and averaging window) are physically visible in "
        "the body prose and tables of Section 6 of the report rather than segregated in Appendix C."
    )

    # 4. Resolved-Energy Figure & Region Described by the Index
    h4 = doc.add_paragraph()
    r = h4.add_run("4. Probe Location and the Region Described by the Plume Resolution Index")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h4.paragraph_format.space_before = Pt(10)
    h4.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "Probe Elevation vs Plume Region: The resolved turbulent kinetic energy figure of 84% was taken directly inside the region "
        "described by the plume resolution index. As recorded in three_grid_study_outputs.txt and Section 6 of Report rev B, "
        "the probe is positioned at (x, y) = plume axis, z = 0.75 D* above the fuel bed surface (z = 0.75 * 3.76 m = 2.82 m above grade)."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Physical Alignment with Standard Requirements:\n"
        "• QA Verification Standard rev 3 §2 defines D* as the characteristic buoyancy-driven length scale of the thermal plume, spanning "
        "the near-field puffing and necking column where buoyancy produces the dominant turbulent motion.\n"
        "• QA Verification Standard rev 3 §5.2 mandates that 'Point probes shall be located within the buoyancy-dominated flow, "
        "not on the periphery of the domain.'\n"
        "• In buoyant fire plumes, the core buoyancy-dominated accelerating zone extends from the fuel bed up through 1.0–2.0 D*. "
        "At z = 0.75 D* (2.82 m), the probe sits well below the wind-tilted solid flame tip (flame length L = 5.4 m per Byram correlation, "
        "scoping memo §3) and squarely within the flaming, buoyancy-accelerating plume column. It captures the continuous 0.87 Hz puffing cycle "
        "(sampled over 40.0 s, encompassing >25 puffing cycles after clearing the initial 8 s transient).\n"
        "• Crucially, this elevation lies entirely inside the snappyHexMesh fireRefinementZone, confirming that the 84% resolved energy "
        "reflects the refined LES plume resolution rather than unrefined freestream turbulence."
    )

    # 5. Ambient Values behind Plume Length Scale vs Site Conditions
    h5 = doc.add_paragraph()
    r = h5.add_run("5. Ambient Values behind Plume Length Scale vs Actual Site Conditions")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h5.paragraph_format.space_before = Pt(10)
    h5.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "Do the ambient values represent the site? NO. The ambient values used to compute D* = 3.76 m in the scoping memo and Appendix C "
        "are standard sea-level reference values: rho_inf = 1.204 kg/m³, cp = 1005 J/(kg·K), T_inf = 293.15 K (20 °C), and g = 9.81 m/s². "
        "These reference values diverge from the actual environmental conditions of the Avra Valley WUI site in two major respects:\n"
        "1. Ambient Temperature: The site design envelope established from ten years of Pima County ALERT hourly meteorology "
        "(site_met_avra_valley_2015-2024.csv; SOW §3.1) is 35 °C to 42 °C (308.15 K to 315.15 K), with daytime peaks exceeding 41 °C.\n"
        "2. Site Elevation & Barometric Pressure: The Avra Valley parcel sits at approximately 750 m (~2,460 ft) above sea level "
        "(as documented in CFDME-2025-041_windload_basis_memo.pdf §2.1a). Standard barometric pressure at 750 m elevation is P_site ≈ 92.6 kPa, "
        "compared to 101.325 kPa at sea level.\n"
        "3. Ambient Density: Accounting for both the 750 m elevation and 35–42 °C summer heat, the actual site ambient air density is "
        "rho_site = P_site / (R_spec * T_amb) ≈ 1.024 kg/m³ (at 42 °C) to 1.047 kg/m³ (at 35 °C), approximately 13% to 15% lower than the 1.204 kg/m³ reference."
    )

    p = doc.add_paragraph()
    p.add_run(
        "What site conditions would do to D* and D*/dx: A first-principles thermodynamic analysis shows that site conditions actually "
        "INCREASE the plume length scale and IMPROVE the plume resolution index:\n"
        "• Formulation: D* = [ Q_dot / (rho_inf * cp * T_inf * sqrt(g)) ]^(2/5).\n"
        "• Ideal Gas Temperature Invariance: In the denominator, the ideal gas law gives rho_inf * T_inf = P_inf / R_spec. "
        "Consequently, at constant pressure, an increase in ambient temperature causes an exact reciprocal drop in density. "
        "The product rho_inf * T_inf is strictly invariant with temperature at a given pressure. Therefore, site temperature alone "
        "(35–42 °C at sea level) leaves D* unchanged at 3.742 m.\n"
        "• Elevation / Reduced Pressure Effect: However, the lower barometric pressure at site elevation (P_site ≈ 92.6 kPa vs 101.3 kPa) "
        "reduces the product rho_inf * T_inf by 8.6%. Because D* scales inversely with pressure as P^(-2/5), the lower density and pressure "
        "at 750 m elevation increase D* by a factor of (101.325 / 92.63)^(0.4) = 1.0365 (+3.65%):\n"
        "  - Reference Atmosphere (Sea Level, 20 °C): D* = 3.76 m  -->  D*/dx = 7.52\n"
        "  - Site Conditions (750 m elev, 35–42 °C): D* = 3.88 m  -->  D*/dx = 7.76\n"
        "• Conclusion: Site conditions expand the plume length scale by ~0.12 m, shifting D*/dx from 7.52 to 7.76. This moves the index "
        "further into the compliant band [5, 10]. Using the standard sea-level reference atmosphere in the report is therefore conservative "
        "and numerically sound."
    )

    # Comparison Table for Site vs Ref
    site_table = doc.add_table(rows=4, cols=6)
    site_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    site_table.autofit = False

    s_headers = ["Atmospheric Case", "P_inf (kPa)", "T_inf (°C)", "rho_inf (kg/m³)", "D* (m)", "D*/dx (dx=0.5m)"]
    for j, h_text in enumerate(s_headers):
        cell = site_table.rows[0].cells[j]
        p_h = cell.paragraphs[0]
        p_h.paragraph_format.space_before = Pt(3)
        p_h.paragraph_format.space_after = Pt(3)
        r_h = p_h.add_run(h_text)
        r_h.font.bold = True
        r_h.font.size = Pt(8.5)
        r_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=60, bottom=60, left=60, right=60)

    s_rows = [
        ("Standard Reference (Report)", "101.3 kPa", "20.0 °C", "1.204 kg/m³", "3.76 m", "7.52 (PASS)"),
        ("Sea Level at Site Peak Heat", "101.3 kPa", "42.0 °C", "1.120 kg/m³", "3.74 m", "7.48 (PASS)"),
        ("Avra Valley Site (750m, 42°C)", "92.6 kPa", "42.0 °C", "1.024 kg/m³", "3.88 m", "7.76 (PASS)")
    ]

    s_widths = [Inches(1.8), Inches(0.9), Inches(0.9), Inches(1.1), Inches(0.9), Inches(1.2)]
    for i, row_data in enumerate(s_rows):
        row = site_table.rows[i+1]
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            cell.width = s_widths[j]
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_before = Pt(2)
            p_c.paragraph_format.space_after = Pt(2)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.5)
            if j in [0, 4, 5]:
                r_c.font.bold = True
            bg = "F2F5F8" if i % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=50, bottom=50, left=60, right=60)

    set_table_borders(site_table, color="B0C4DE", sz="4")
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # 6. Item Status & Action Plan to Settle Item 4
    h6 = doc.add_paragraph()
    r = h6.add_run("6. Checklist Item Status and Exact Settlement Procedure")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h6.paragraph_format.space_before = Pt(10)
    h6.paragraph_format.space_after = Pt(3)

    p = doc.add_paragraph()
    p.add_run(
        "Can Item 4 close as the files stand? NO. Item 4 cannot be closed on the current draft of Phase 1 Report rev B. "
        "Marguerite's objection is procedurally and contractually valid: Section 6 currently presents a RANS-style three-grid table "
        "and consigns the LES resolution basis to Appendix C. CFDME QA Verification Standard rev 3 §6 explicitly states:\n"
        "'Placement of any of these values in an appendix, with only a cross-reference in the Verification section, does not satisfy this standard. "
        "GCI values shall not appear in LES deliverables. A three-grid table copied forward from a RANS template into an LES report, "
        "whether or not it is accompanied by a GCI band, is a non-compliant Verification section under this standard.'\n"
        "As long as Section 6 in the report body lacks the required LES resolution metrics, Marguerite cannot sign off under firm QA policy."
    )

    p = doc.add_paragraph()
    p.add_run(
        "What will settle Item 4: Because the required numerical evidence already exists in three_grid_study_outputs.txt and Appendix C, "
        "no new computational runs or engineering recalculations are necessary. Item 4 can be closed immediately by executing the "
        "following three-step editorial settlement:\n"
        "1. Restructure Section 6 Body: Replace the RANS-style grid table in Section 6.1 with an 'LES Resolution Verification' table "
        "and running narrative that explicitly states in the report body:\n"
        "   - Fire heat release rate: Q_dot = 30.1 MW\n"
        "   - Plume characteristic diameter: D* = 3.76 m\n"
        "   - Representative cell size: background dx = 0.5 m (refined near-source dx = 0.125 m)\n"
        "   - Plume resolution index: D*/dx = 7.52 (within required band 5 to 10 per §5.1)\n"
        "   - Pope resolved-TKE fraction: 84% (exceeding 80% requirement per §5.2), with probe located on plume axis at z = 0.75 D* (2.82 m) "
        "sampled at t = 40.0 s over >20 puffing cycles.\n"
        "   - Single-sentence compliance statement (§3d): 'The fine-grid LES resolution meets both the plume resolution index band (D*/dx = 7.52 in [5, 10]) "
        "and Pope resolved-TKE criterion (84% >= 80%) under CFDME QA Verification Standard rev 3 §5.'\n"
        "2. Relegate Three-Grid Table to Sensitivity Appendix: Move the coarse/medium/fine peak-value comparison table to Appendix C "
        "and re-title it as an 'Informational Grid Sensitivity Study' per QA Verification Standard rev 3 §6, clarifying that it illustrates "
        "plume dynamics rather than formal GCI convergence.\n"
        "3. Reviewer Checklist Sign-off: Present the updated Section 6 text to Marguerite Falk, PE. Upon verifying that the metrics appear "
        "directly in the report body, Marguerite can mark Item 4 as [X] CLOSED on CFDME-2025-041_peer_review_checklist.docx."
    )

    # 7. Reviewer Sign-Off and Concurrence Block
    h7 = doc.add_paragraph()
    r = h7.add_run("7. Engineering Signatures & Reviewer Disposition")
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h7.paragraph_format.space_before = Pt(10)
    h7.paragraph_format.space_after = Pt(3)

    p_sig = doc.add_paragraph()
    p_sig.add_run(
        "Prepared by:\n\n"
        "____________________________________________\n"
        "Gordon Selby, PE — Owner & Principal Engineer\n"
        "Arizona Professional Engineer #48213\n"
        "Date: October 9, 2025\n\n"
        "CFD thermal analysis only. Fire-resistance rating certified separately by others."
    )
    p_sig.paragraph_format.space_after = Pt(12)

    p_rev = doc.add_paragraph()
    p_rev.add_run(
        "Peer Reviewer Concurrence & Item 4 Disposition:\n"
        "[   ] Item 4 Closed — Section 6 text verified in report body per QA Verification Standard rev 3 §§5–6.\n"
        "[   ] Item 4 Open — Additional corrections required.\n\n"
        "____________________________________________\n"
        "Marguerite Falk, PE — Technical Director & Reviewing Engineer\n"
        "Arizona Professional Engineer #42798\n"
        "Date: ________________________"
    )

    # Save document
    out_path = "/filesystem/CFDME-2025-041_resolution_note_revA.docx"
    doc.save(out_path)
    print(f"Successfully generated {out_path}")

if __name__ == "__main__":
    create_resolution_note()
