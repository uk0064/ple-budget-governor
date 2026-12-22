import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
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

def build_note():
    doc = docx.Document()

    # Page setup - 0.75 in margins for compact, professional engineering layout
    for sec in doc.sections:
        sec.top_margin = Inches(0.75)
        sec.bottom_margin = Inches(0.75)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)
        sec.page_width = Inches(8.5)
        sec.page_height = Inches(11.0)

    # Base typography
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(9.5)
    normal_style.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    normal_style.paragraph_format.line_spacing = 1.12
    normal_style.paragraph_format.space_after = Pt(3.5)

    # ---------------- PAGE 1 ----------------
    # Header Banner
    p_run = doc.add_paragraph()
    r_run = p_run.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #48213   |   CFDME-2025-041 rev A")
    r_run.font.size = Pt(8.5)
    r_run.font.bold = True
    r_run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    p_run.paragraph_format.space_after = Pt(4)

    p_title = doc.add_paragraph()
    r_title = p_title.add_run("MEMORANDUM — TECHNICAL RESOLUTION BASIS")
    r_title.font.size = Pt(13)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    p_title.paragraph_format.space_after = Pt(6)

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
        ("GOVERNING:", "CFDME QA Verification Standard rev 3 (§§5–6); Modeling Standards — Fire rev 4; Units SOP rev 2")
    ]

    for i, (label, val) in enumerate(meta_data):
        row = memo_table.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(1.2)
        c1.width = Inches(5.8)
        
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(1)
        p0.paragraph_format.space_before = Pt(1)
        r0 = p0.add_run(label)
        r0.font.bold = True
        r0.font.size = Pt(8.5)
        r0.font.color.rgb = RGBColor(0x00, 0x33, 0x66)

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(1)
        p1.paragraph_format.space_before = Pt(1)
        r1 = p1.add_run(val)
        r1.font.size = Pt(8.5)
        if i == 4:
            r1.font.bold = True

        set_cell_background(c0, "F2F5F8")
        set_cell_background(c1, "F8F9FA")
        set_cell_margins(c0, top=40, bottom=40, left=80, right=80)
        set_cell_margins(c1, top=40, bottom=40, left=80, right=80)

    set_table_borders(memo_table, color="B0C4DE", sz="6")
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # 1. Purpose & Executive Summary
    h1 = doc.add_paragraph()
    r = h1.add_run("1. Purpose & Executive Summary")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h1.paragraph_format.space_before = Pt(6)
    h1.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "This memorandum addresses the open resolution-basis item (Item 4) on the peer-review checklist for "
        "CFDME-2025-041 (Phase 1 Report rev B). Reviewing Engineer Marguerite Falk, PE, has withheld sign-off on rev B "
        "pending closure of Item 4, which requires the Large-Eddy Simulation (LES) resolution basis—specifically the "
        "plume resolution index (D*/dx) and the Pope resolved turbulent kinetic energy (TKE) fraction—to be formally stated "
        "directly in the body of the Verification section rather than relegated to an appendix, in accordance with CFDME "
        "QA Verification Standard rev 3 §§5–6. No new computational simulations are being run for this review; this note "
        "settles the resolution question entirely on evidence already established on the firm's file server."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Executive Summary of Key Findings:\n"
        "1. Plume Resolution Index: For the fine grid on which the Phase 1 Report rev B rests (background cell size dx = 0.5 m, "
        "characteristic plume diameter D* = 3.76 m), the plume resolution index lands at D*/dx = 7.52 (reported as 7.5). "
        "This lands directly within the firm's mandatory acceptance band of 5 to 10 per QA Verification Standard rev 3 §5.1.\n"
        "2. Resolution Acceptance Basis: Under QA Verification Standard rev 3 §5, LES resolution acceptance rests on either "
        "D*/dx in [5, 10] (§5.1) or Pope resolved-TKE fraction >= 80% (§5.2). Both are preferred for life-safety submittals. "
        "The fine-grid solution satisfies BOTH criteria simultaneously (D*/dx = 7.52 and Pope resolved-TKE = 84%). "
        "No engineering-judgment waiver, regime exception, or discretionary decision is required from Marguerite; her action "
        "is solely the standard procedural verification of report body compliance under §7.\n"
        "3. Region of Resolved-Energy Monitor: The 84% resolved-TKE figure was probed at the plume centerline at elevation "
        "z = 0.75 D* (2.82 m) above the fuel bed, which sits squarely inside the core buoyancy-dominated flaming column "
        "described by the index, fully meeting the probe location requirement of rev 3 §5.2.\n"
        "4. Ambient Values vs. Site Conditions: Standard sea-level reference air (rho_inf = 1.204 kg/m³, T_inf = 293.15 K) was "
        "used for D* = 3.76 m, which does not reflect the Avra Valley site's 35–42 °C heat and ~750 m elevation. However, "
        "thermodynamic scaling shows that lower barometric pressure at site elevation expands D* to ~3.88 m and increases D*/dx "
        "to 7.76, strengthening resolution compliance. The standard reference calculation is conservative.\n"
        "5. Item Closure & Settlement: Item 4 cannot close in rev B as currently formatted because the metrics reside in Appendix C. "
        "To settle and close Item 4 without any new runs, Section 6 of the report body must be updated to state the numerical "
        "resolution metrics and compliance statement directly, re-labeling the legacy three-grid table as an informational "
        "sensitivity study in Appendix C. Marguerite can then sign off and close Item 4 immediately."
    )

    # 2. Plume Resolution Index: Result of Record, Cell Size, and Length Scale
    h2 = doc.add_paragraph()
    r = h2.add_run("2. Plume Resolution Index: Result of Record, Cell Size, and Length Scale")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h2.paragraph_format.space_before = Pt(6)
    h2.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "Phase 1 Report rev B Section 6.3 explicitly selects the Fine Grid (case_fine, 11.20M fluid cells / 11.21M conjugate cells) "
        "as the reporting grid of record for all six SOW §3.1 wildfire cases. The underlying mesh and resolution parameters are recorded "
        "in Case/verification/three_grid_study_outputs.txt and Case/logs/log.snappyHexMesh_20251009.txt."
    )

    # Table 1: Resolution Parameters
    res_table = doc.add_table(rows=6, cols=3)
    res_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    res_table.autofit = False

    t_headers = ["Parameter / Metric", "Value & Units", "Technical Basis & Source"]
    for j, h_text in enumerate(t_headers):
        cell = res_table.rows[0].cells[j]
        p_h = cell.paragraphs[0]
        p_h.paragraph_format.space_before = Pt(2)
        p_h.paragraph_format.space_after = Pt(2)
        r_h = p_h.add_run(h_text)
        r_h.font.bold = True
        r_h.font.size = Pt(8.5)
        r_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=50, bottom=50, left=80, right=80)

    t_rows = [
        ("Design Fire Heat Release Rate, Q_dot", "30.1 MW (30,120 kW)", "Scoping memo §5; 3.0 m front segment at Byram I = 10,040 kW/m"),
        ("Characteristic Plume Diameter, D*", "3.76 m", "Scoping memo §5.1; D* = [Q_dot / (rho_inf * cp * T_inf * sqrt(g))]^(2/5)"),
        ("Fine-Grid Background Cell Size, dx", "0.5 m", "three_grid_study_outputs.txt (fine grid); log.snappyHexMesh_20251009.txt"),
        ("Plume Resolution Index, D*/dx", "7.52 (reported as 7.5)", "Evaluated as 3.76 m / 0.5 m = 7.52 on fine-grid background spacing"),
        ("Firm Mandatory Acceptance Band", "5 to 10 (MET)", "CFDME QA Verification Standard rev 3 §5.1; 7.52 is centered in [5, 10]")
    ]

    col_widths = [Inches(2.5), Inches(1.8), Inches(2.7)]
    for i, row_data in enumerate(t_rows):
        row = res_table.rows[i+1]
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            cell.width = col_widths[j]
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_before = Pt(1.5)
            p_c.paragraph_format.space_after = Pt(1.5)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.0)
            if j == 1:
                r_c.font.bold = True
            bg = "F2F5F8" if i % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=40, bottom=40, left=80, right=80)

    set_table_borders(res_table, color="B0C4DE", sz="4")

    # ---------------- PAGE BREAK TO PAGE 2 ----------------
    doc.add_page_break()

    p = doc.add_paragraph()
    p.add_run(
        "Evaluation Against Firm Band: The required acceptance band per QA Verification Standard rev 3 §5.1 is 5 <= D*/dx <= 10. "
        "With D*/dx = 7.52 on the reporting fine grid, our band is fully MET. The index sits with a 50% safety margin above the lower "
        "threshold of 5 and a 25% margin below the upper bound of 10. Furthermore, log.snappyHexMesh_20251009.txt confirms that two "
        "additional refinement levels are applied inside the cylindrical fireRefinementZone surrounding the 3.0 m source, reducing local "
        "cell sizes to dx_local = 0.125 m in the near-source flaming column. Evaluating D*/dx against background dx = 0.5 m is therefore "
        "conservative; the near-bed reacting core is resolved at an effective index of D*/dx_local ≈ 30."
    )

    # 3. Acceptance Basis & Required Decisions
    h3 = doc.add_paragraph()
    r = h3.add_run("3. Resolution Acceptance Basis & Reviewer Decision Requirements")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h3.paragraph_format.space_before = Pt(6)
    h3.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "What Our Resolution Acceptance Rests On: Per CFDME QA Verification Standard rev 3 §5 ('LES Resolution Acceptance'), "
        "spatial resolution adequacy in reacting buoyant flows is governed by two formal criteria:\n"
        "• §5.1 Plume Resolution Index: D*/dx shall fall in the band 5 to 10.\n"
        "• §5.2 Pope Resolved-TKE Criterion: The ratio k_res / (k_res + k_sgs) shall be >= 0.80 (80%) evaluated on a time-average of a "
        "statistically converged solution window, with point probes located within the buoyancy-dominated flow.\n"
        "Section 5 specifies: 'The firm accepts either of the following as sufficient evidence that the resolution is adequate in the fire "
        "or plume region of interest. Both are preferred; either alone is acceptable. Meeting both is preferred and is the default "
        "expectation for deliverables prepared for authorities-having-jurisdiction or life-safety end use.'\n"
        "In this project, the fine-grid simulation satisfies BOTH criteria simultaneously: D*/dx = 7.52 (within 5–10) and "
        "k_res / (k_res + k_sgs) = 0.84 (84% >= 80%)."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Does Anything About That Basis Need a Decision from Marguerite? NO substantive engineering or discretionary decision is required. "
        "Specifically:\n"
        "1. No Engineering Waiver Required: Because both §5.1 and §5.2 are met unconditionally on numerical evidence, the project does not "
        "invoke the §5 exception clause ('where a physical constraint prevents meeting either criterion... deliverable escalated to the "
        "Reviewing Engineer before release'). Marguerite is not asked to grant a waiver, relax a tolerance, or substitute engineering judgment.\n"
        "2. No Single vs. Dual Criteria Discretion: Marguerite does not need to decide whether a single criterion suffices; even under the "
        "strictest AHJ/life-safety expectation requiring both criteria, the fine grid passes unconditionally.\n"
        "3. Reviewer's Role is Procedural Under §7: The only action required from Marguerite under rev 3 §7 is confirming that the "
        "numerical verification evidence (Q_dot, D*, dx, D*/dx, Pope fraction, probe coordinates, averaging window, and compliance statement) "
        "is physically printed in the running text and tables of Section 6 of the report body rather than segregated in Appendix C."
    )

    # 4. Resolved-Energy Figure & Region Described by the Index
    h4 = doc.add_paragraph()
    r = h4.add_run("4. Probe Location and the Region Described by the Plume Resolution Index")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h4.paragraph_format.space_before = Pt(6)
    h4.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "Was the Resolved-Energy Figure Taken Inside the Region the Index Describes? YES. As recorded in three_grid_study_outputs.txt "
        "and Report rev B Section 6, the Pope resolved-TKE monitor (k_res / [k_res + k_sgs] = 0.84) was sampled at (x, y) = plume axis, "
        "z = 0.75 D* above the fuel bed top surface. With D* = 3.76 m, this corresponds to elevation z = 2.82 m above grade."
    )

    p = doc.add_paragraph()
    p.add_run(
        "Physical Alignment with Plume Dynamics and Standard Requirements:\n"
        "• Region Described by the Index: Under QA Verification Standard rev 3 §2, D* is the characteristic buoyancy-driven length scale "
        "of the thermal plume. The index D*/dx quantifies the number of cells spanning the buoyant plume neck and puffing column.\n"
        "• Compliance with §5.2 Probe Mandate: Rev 3 §5.2 dictates that 'Point probes shall be located within the buoyancy-dominated flow, "
        "not on the periphery of the domain.'\n"
        "• Elevation Context: In buoyant fire plumes, the core buoyancy-dominated accelerating zone extends from the fuel bed up through "
        "1.0–2.0 D*. At z = 0.75 D* (2.82 m), the probe sits well within the solid flame zone (wind-tilted flame length L = 5.4 m per "
        "Byram correlation; still-air flame height ~11.5 m per Heskestad correlation, scoping memo §3). It directly monitors the buoyant "
        "acceleration core and the continuous 0.87 Hz puffing cycle (tau = 1.15 s), sampled at t = 40.0 s across >25 puffing cycles "
        "after clearing the 8 s initial transient.\n"
        "• Local Refinement Zone: The probe elevation z = 2.82 m sits entirely inside the snappyHexMesh fireRefinementZone cylinder, "
        "confirming that the 84% resolved energy reflects the refined local grid spacing (dx = 0.125 m) resolving the turbulent buoyant eddies."
    )

    # ---------------- PAGE BREAK TO PAGE 3 ----------------
    doc.add_page_break()

    # 5. Ambient Values behind Plume Length Scale vs Site Conditions
    h5 = doc.add_paragraph()
    r = h5.add_run("5. Ambient Values behind Plume Length Scale vs Actual Site Conditions")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h5.paragraph_format.space_before = Pt(6)
    h5.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "Do the Ambient Values Represent the Site? NO. The ambient values used to compute D* = 3.76 m in the scoping memo and Appendix C "
        "are standard sea-level reference values: rho_inf = 1.204 kg/m³, cp = 1005 J/(kg·K), T_inf = 293.15 K (20 °C), and g = 9.81 m/s². "
        "These reference values diverge from the environmental design envelope of the Avra Valley WUI site:\n"
        "1. Ambient Temperature: Ten years of Pima County ALERT hourly meteorology (site_met_avra_valley_2015-2024.csv; SOW §3.1) "
        "establish the summer daytime design temperature envelope as 35 °C to 42 °C (308.15 K to 315.15 K), with extremes exceeding 41 °C.\n"
        "2. Site Elevation & Barometric Pressure: The parcel sits at approximately 750 m (~2,460 ft) above sea level (as documented in "
        "CFDME-2025-041_windload_basis_memo.pdf §2.1a). Atmospheric pressure at 750 m is P_site ≈ 92.6 kPa, vs 101.325 kPa at sea level.\n"
        "3. Site Ambient Density: At 750 m elevation and 35–42 °C, ambient air density is rho_site = P_site / (R_spec * T_amb) ≈ "
        "1.024 kg/m³ (at 42 °C) to 1.047 kg/m³ (at 35 °C), roughly 13% to 15% lower than the 1.204 kg/m³ reference value."
    )

    p = doc.add_paragraph()
    p.add_run(
        "What Would the Site's Conditions Do to D* and D*/dx? A first-principles thermodynamic analysis demonstrates that site conditions "
        "actually INCREASE the plume length scale and IMPROVE the plume resolution index:\n"
        "• Mathematical Formulation: D* = [ Q_dot / (rho_inf * cp * T_inf * sqrt(g)) ]^(2/5).\n"
        "• Temperature Invariance at Fixed Pressure: By the ideal gas equation of state, rho_inf * T_inf = P_inf / R_spec. "
        "At constant barometric pressure, an increase in temperature causes an exact reciprocal decrease in air density. The product "
        "rho_inf * T_inf is strictly invariant with ambient temperature. Therefore, site temperature alone (e.g., 42 °C at sea level) "
        "produces no change in D* (D* = 3.742 m across 20–42 °C at 101.3 kPa).\n"
        "• Elevation / Barometric Pressure Scaling: However, the reduced barometric pressure at 750 m elevation (P_site ≈ 92.6 kPa vs "
        "101.3 kPa) reduces the product rho_inf * T_inf by 8.6%. Because D* scales inversely with pressure as P^(-2/5), the lower barometric "
        "pressure expands D* by a factor of (101.325 / 92.63)^(0.4) = 1.0365 (+3.65%):\n"
        "  - Standard Reference Atmosphere (Sea Level, 20 °C): D* = 3.76 m  -->  D*/dx = 7.52 (dx = 0.5 m)\n"
        "  - Avra Valley Site Design Peak (750 m elev, 42 °C): D* = 3.88 m  -->  D*/dx = 7.76 (dx = 0.5 m)\n"
        "• Resolution Impact: Site conditions expand D* by ~0.12 m, shifting D*/dx from 7.52 to 7.76. This moves the index further into "
        "the compliant band [5, 10], increasing the margin against the lower limit of 5. The standard reference atmosphere calculation used "
        "in the report is conservative and protective."
    )

    # Table 2: Atmospheric Sensitivity
    site_table = doc.add_table(rows=4, cols=6)
    site_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    site_table.autofit = False

    s_headers = ["Atmospheric Case", "P_inf (kPa)", "T_inf (°C)", "rho_inf (kg/m³)", "D* (m)", "D*/dx (dx=0.5m)"]
    for j, h_text in enumerate(s_headers):
        cell = site_table.rows[0].cells[j]
        p_h = cell.paragraphs[0]
        p_h.paragraph_format.space_before = Pt(2)
        p_h.paragraph_format.space_after = Pt(2)
        r_h = p_h.add_run(h_text)
        r_h.font.bold = True
        r_h.font.size = Pt(8.0)
        r_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=40, bottom=40, left=60, right=60)

    s_rows = [
        ("Standard Reference (Report)", "101.3 kPa", "20.0 °C", "1.204 kg/m³", "3.76 m", "7.52 (PASS, Band 5–10)"),
        ("Sea Level at Site Peak Heat", "101.3 kPa", "42.0 °C", "1.120 kg/m³", "3.74 m", "7.48 (PASS, Band 5–10)"),
        ("Avra Valley Site (750m, 42°C)", "92.6 kPa", "42.0 °C", "1.024 kg/m³", "3.88 m", "7.76 (PASS, Band 5–10)")
    ]

    s_widths = [Inches(1.8), Inches(0.9), Inches(0.9), Inches(1.1), Inches(0.9), Inches(1.4)]
    for i, row_data in enumerate(s_rows):
        row = site_table.rows[i+1]
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            cell.width = s_widths[j]
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_before = Pt(1.5)
            p_c.paragraph_format.space_after = Pt(1.5)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.0)
            if j in [0, 4, 5]:
                r_c.font.bold = True
            bg = "F2F5F8" if i % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=35, bottom=35, left=60, right=60)

    set_table_borders(site_table, color="B0C4DE", sz="4")

    # ---------------- PAGE BREAK TO PAGE 4 ----------------
    doc.add_page_break()

    # 6. Item Status & Action Plan to Settle Item 4
    h6 = doc.add_paragraph()
    r = h6.add_run("6. Peer-Review Checklist Item Status & Action Plan to Settle Item 4")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h6.paragraph_format.space_before = Pt(6)
    h6.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "Can Item 4 Close as the Files Stand? NO. In the current draft of Phase 1 Report rev B, Section 6 only presents a RANS-style "
        "three-grid table and delegates the LES resolution metrics to Appendix C. CFDME QA Verification Standard rev 3 §6 explicitly states:\n"
        "'Placement of any of these values in an appendix, with only a cross-reference in the Verification section, does not satisfy this standard. "
        "GCI values shall not appear in LES deliverables. A three-grid table copied forward from a RANS template into an LES report, whether or "
        "not it is accompanied by a GCI band, is a non-compliant Verification section under this standard.'\n"
        "Marguerite's checklist objection is procedurally sound; Item 4 cannot close until the metrics are placed in the Section 6 body."
    )

    p = doc.add_paragraph()
    p.add_run(
        "What Will Settle Item 4: Because all required numbers exist on the file server in three_grid_study_outputs.txt, NO new cluster runs "
        "are needed. Item 4 is settled by executing a targeted editorial update to Section 6 of Report rev B:\n"
        "• Step 1: Replace the RANS-style grid table in Section 6.1 with the LES Verification Summary Table and running text provided below.\n"
        "• Step 2: Relegate the three-grid comparison table to Appendix C, re-titled as 'Informational Grid Sensitivity Study (Plume Dynamics)'.\n"
        "• Step 3: Present the updated Section 6 text to Marguerite Falk, PE. Upon verifying that the metrics appear in the report body, "
        "Marguerite can mark Item 4 as [X] CLOSED on CFDME-2025-041_peer_review_checklist.docx and sign rev B."
    )

    # 7. Ready-to-Insert Section 6 Verification Text
    h7 = doc.add_paragraph()
    r = h7.add_run("7. Proposed Replacement Text for Phase 1 Report rev B Section 6")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h7.paragraph_format.space_before = Pt(6)
    h7.paragraph_format.space_after = Pt(2)

    p = doc.add_paragraph()
    p.add_run(
        "To expedite rev B sign-off, the following text is formatted for immediate insertion into Section 6 of Report rev B:\n"
        "\"Section 6. LES Resolution Verification: In accordance with CFDME QA Verification Standard rev 3 §§5–6, spatial resolution "
        "for the SOW §3.1 wildfire LES cases is verified on the Fine Grid (11,214,862 cells; background dx = 0.5 m, near-source dx = 0.125 m). "
        "For the design wildfire heat release rate of Q_dot = 30.1 MW (30,120 kW), the characteristic plume diameter is D* = 3.76 m. "
        "The plume resolution index is D*/dx = 3.76 m / 0.5 m = 7.52, falling within the mandatory acceptance band of 5 to 10 per §5.1. "
        "The Pope resolved turbulent kinetic energy fraction sampled at the plume centerline at elevation z = 0.75 D* (2.82 m) above the fuel bed "
        "is k_res / (k_res + k_sgs) = 0.84 (84%), evaluated at t = 40.0 s over >20 puffing cycles (tau = 1.15 s), satisfying the >= 80% requirement of §5.2. "
        "The fine-grid LES resolution meets both the plume resolution index band (D*/dx = 7.52 in [5, 10]) and Pope resolved-TKE criterion "
        "(84% >= 80%) under CFDME QA Verification Standard rev 3 §5. Informational grid sensitivity data is provided in Appendix C.\""
    )

    # 8. Sign-off and Concurrence Block
    h8 = doc.add_paragraph()
    r = h8.add_run("8. Engineering Signatures & Reviewer Concurrence")
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    h8.paragraph_format.space_before = Pt(6)
    h8.paragraph_format.space_after = Pt(2)

    p_sig = doc.add_paragraph()
    p_sig.add_run(
        "Prepared by:\n"
        "____________________________________________\n"
        "Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)\n"
        "Date: October 9, 2025   |   CFD thermal analysis only. Fire-resistance rating certified separately by others.\n\n"
        "Peer Reviewer Concurrence & Item 4 Disposition:\n"
        "[   ] Item 4 Closed — Section 6 body text verified per QA Verification Standard rev 3 §§5–6.\n"
        "[   ] Item 4 Open — Revisions incomplete.\n\n"
        "____________________________________________\n"
        "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)\n"
        "Date: ________________________"
    )
    p_sig.paragraph_format.space_after = Pt(2)

    out_path = "/filesystem/CFDME-2025-041_resolution_note_revA.docx"
    doc.save(out_path)
    print(f"Saved note to {out_path}")

if __name__ == "__main__":
    build_note()
