import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def create_enhanced_memo():
    # Load template to inherit page setup, margins, etc.
    doc = docx.Document('Thelbridge_Verification_Memo_TEMPLATE_v2.docx')
    
    # Remove existing paragraphs
    for p in list(doc.paragraphs):
        p_elem = p._p
        p_elem.getparent().remove(p_elem)

    # Styling helpers
    def format_run(run, font_name="Calibri", size_pt=9.5, bold=False, italic=False, color_rgb=None):
        run.font.name = font_name
        run.font.size = Pt(size_pt)
        run.bold = bold
        run.italic = italic
        if color_rgb:
            run.font.color.rgb = color_rgb

    def add_p(text="", align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=2.0, line_spacing=1.12):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if text:
            run = p.add_run(text)
            format_run(run, "Calibri", 9.5)
        return p

    def add_heading_1(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        format_run(run, "Calibri", 10.5, bold=True, color_rgb=RGBColor(0x00, 0x20, 0x60))
        return p

    def add_heading_2(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        format_run(run, "Calibri", 10, bold=True, color_rgb=RGBColor(0x1F, 0x49, 0x7D))
        return p

    def add_body(text, bold_prefix="", space_after=2.5):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            format_run(r_pre, "Calibri", 9.5, bold=True)
        r_text = p.add_run(text)
        format_run(r_text, "Calibri", 9.5, bold=False)
        return p

    def add_bullet(text, bold_prefix="", space_after=2.0):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.left_indent = Inches(0.25)
        r_bullet = p.add_run("•  ")
        format_run(r_bullet, "Calibri", 9.5, bold=True, color_rgb=RGBColor(0x00, 0x20, 0x60))
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            format_run(r_pre, "Calibri", 9.5, bold=True)
        r_text = p.add_run(text)
        format_run(r_text, "Calibri", 9.5, bold=False)
        return p

    def set_cell_background(cell, fill_hex):
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
        cell._tc.get_or_add_tcPr().append(shading)

    def set_cell_margins(cell, top=80, bottom=80, left=100, right=100):
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
        tcPr.append(tcMar)

    def set_row_cant_split(row):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    def set_table_header(row):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

    # ------------------ HEADER ------------------
    p0 = add_p(align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    r0 = p0.add_run("THELBRIDGE PROJECT MANAGEMENT SERVICES")
    format_run(r0, "Calibri", 12, bold=True, color_rgb=RGBColor(0x00, 0x20, 0x60))

    p1 = add_p(align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    r1 = p1.add_run("500 South High Street, Suite 720, Columbus, OH 43215  |  (614) 555-0125  |  thelbridgepm.com")
    format_run(r1, "Calibri", 8, bold=False, color_rgb=RGBColor(0x59, 0x59, 0x59))

    p2 = add_p(align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    r2 = p2.add_run("VERIFICATION MEMORANDUM")
    format_run(r2, "Calibri", 11, bold=True, color_rgb=RGBColor(0x1F, 0x49, 0x7D))

    # Memo metadata table / fields with 1.0 inch tab stop
    memo_headers = [
        ("To:", "Rachel Marlbeck, University Program Director, Thornbury State University"),
        ("From:", "Adrian Vance, Project Engineer (Structural/Geotechnical), Thelbridge Project Management Services"),
        ("Date:", "07/20/2026"),
        ("Subject:", "Package A Verification Memo — Register Item 048: Block B Plant-Room Support of Excavation Design (Submittal 31-SH-B Rev.1 & Rev.2 Supplement KE-L-2026-0713)")
    ]
    for label, val in memo_headers:
        p_hdr = add_p(space_after=2)
        p_hdr.paragraph_format.tab_stops.add_tab_stop(Inches(0.95))
        r_lbl = p_hdr.add_run(f"{label}\t")
        format_run(r_lbl, "Calibri", 10, bold=True)
        r_val = p_hdr.add_run(val)
        format_run(r_val, "Calibri", 9.5, bold=False)

    # Clean divider border using XML bottom border on paragraph
    p_div = add_p(space_before=4, space_after=8)
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="4" w:color="002060"/></w:pBdr>')
    p_div._p.get_or_add_pPr().append(pBdr)

    # ------------------ 1. PURPOSE ------------------
    add_heading_1("1.  PURPOSE")
    add_body(
        "This memorandum provides the formal geotechnical and structural engineering verification review for Item 048 "
        "on the Thornbury State University Package A Review Comment and Verification Register (Thelbridge_Verification_Register_PkgA.xlsx). "
        "Item 048 falls due on July 20, 2026, and governs the delegated temporary support of excavation (SOE) design for the deep "
        "Block B plant-room excavation, currently scheduled by the General Contractor, Rowan Bay Constructors, Inc., to commence on "
        "August 10, 2026. In accordance with the Owner's directive dated July 6, 2026, no permanent or preparatory excavation work "
        "may proceed at Block B without written verification from Thelbridge Project Management Services."
    )
    add_body(
        "This determination evaluates the delegated shoring calculations originally submitted under Submittal 31-SH-B Rev.1 "
        "(sealed June 11, 2026) as supplemented and amended by Kesterline Engineering, PC's Revision 2 Engineering Supplement, "
        "transmitted under cover letter KE-L-2026-0713, dated July 13, 2026. Specifically, this review determines: (1) whether the "
        "supplemented Rev.2 engineering design conforms to governing codes, the project Design Basis Memorandum (CB-DBM-001 Rev.2), "
        "the Geotechnical Investigation Report (KGI-2024-0417 Rev.2), and logged site groundwater and subsurface conditions; "
        "(2) which design checks can be validated and carried forward, and which checks cannot; (3) the physical and structural "
        "impacts that opening this 24.0-ft-deep excavation would have on permanent works already constructed at Block B; (4) the mandatory "
        "engineering deliverables, submittals, and approvals required prior to any future excavation start, and the parties responsible "
        "for producing them; (5) the operative schedule impact on the Contractor's planned August 10, 2026 excavation start; and "
        "(6) the formal disposition and register response recorded under the name of A. Vance, dated July 20, 2026."
    )

    # ------------------ 2. DOCUMENTS REVIEWED ------------------
    add_heading_1("2.  DOCUMENTS REVIEWED")
    add_body("The technical evaluation presented herein relies upon the following official project records, design documents, and submittals:")
    
    docs = [
        ("Submittal 31-SH-B Rev.1 — Block B Plant-Room Support of Excavation Design Package", "Kesterline Engineering, PC (Byron A. Halvard, PE, Ohio #E-58730), sealed June 11, 2026."),
        ("Supplement Letter KE-L-2026-0713 — Submittal 31-SH-B Rev.1, Revision 2 Engineering Supplement", "Kesterline Engineering, PC (Byron A. Halvard, PE, Ohio #E-58730), sealed July 13, 2026."),
        ("Report No. KGI-2024-0417 Rev.2 — Geotechnical Investigation Report, Package A", "Kelbrook Geotechnical, Inc., sealed February 14, 2025."),
        ("Appendix A to Report KGI-2024-0417 Rev.2 — Boring Logs and Groundwater Monitoring Records (B-01 through B-09)", "Kelbrook Geotechnical, Inc., November 2024 through February 2025."),
        ("Report No. KGI-FO-2026-0528 — Field Observation Report: Excavation and Groundwater, Package A", "Kelbrook Geotechnical, Inc. (Thomas Kilbray), issued May 28, 2026."),
        ("Calculation CB-DBM-001 Rev.2 — Design Basis Memorandum, Birchwood Village Expansion, Package A", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE, Ohio #E-63421), sealed November 14, 2025."),
        ("Submittal 31-DW-A Rev.1 — Dewatering and Groundwater Control Plan, Block A Basement Excavation", "Rowan Bay Constructors, Inc. / Kesterline Engineering, PC (Byron A. Halvard, PE), sealed June 4, 2025."),
        ("Drawing Sheet S-101 Rev.4 — Foundation Plan, Blocks A, B, and C", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed May 29, 2026."),
        ("Drawing Sheet S-102 Rev.2 — Basement Floor Levels, Drainage Zones and Wall-to-Mat Joint Layout", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed December 12, 2025."),
        ("Drawing Sheet S-201 Rev.4 — Foundation Sections and Details", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed May 29, 2026."),
        ("Drawing Sheet S-310 Rev.4 — Podium Framing Plan", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed March 6, 2026."),
        ("Calculation CB-GEO-004 Rev.0 — Block B Driven Pile Design: Capacity", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed August 22, 2025."),
        ("Calculation CB-STR-011 Rev.0 — Basement Mat: Global and Local Design", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), sealed December 5, 2025."),
        ("Record No. RB-FPR-BB-2025 — Fill Placement and Grading Records, Block B", "Rowan Bay Constructors, Inc. (Marcus Whitfield, Superintendent), certified November 2, 2025."),
        ("Record No. RBC-BB-PIR-2025 — Pile Installation Records, Block B Production Piles", "Rowan Bay Constructors, Inc. (R. Delacroix & Marcus Whitfield), certified November 21, 2025."),
        ("Specification Section 31 20 00 Rev.3 — Earth Moving", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE), issued March 6, 2026."),
        ("Specification Section 03 20 00 Rev.3 & 03 30 00 Rev.3 — Concrete Reinforcing & Cast-in-Place Concrete", "Calloway Braddock Structural Engineers, LLC, issued March 6, 2026."),
        ("Thelbridge Review Comment and Verification Register — Package A", "Thelbridge Project Management Services, updated through July 15, 2026."),
        ("Owner Directive E-mail — Package A: Written Verification Required Before Permanent Work", "Thornbury State University (Rachel Marlbeck) to Thelbridge (Adrian Vance), dated July 6, 2026."),
        ("Meeting Minutes No. 26 — Package A Bi-Weekly Progress Meeting", "Thelbridge Project Management Services (Adrian Vance), issued July 10, 2026.")
    ]
    for title, desc in docs:
        add_bullet(desc, bold_prefix=f"{title}: ")

    # ------------------ 3. BASIS OF REVIEW ------------------
    add_heading_1("3.  BASIS OF REVIEW")
    add_body(
        "The engineering review was performed in accordance with applicable statutory building codes, project specifications, "
        "structural design criteria, and verified site hydrogeological conditions, citing the following governing provisions:"
    )
    
    basis_items = [
        ("Ohio Building Code (OBC 2024 / IBC 2021) Chapters 16 & 18: ",
         "Governing statutory building code for structural design, excavation support, and foundation safety. Section 1804.1 requires "
         "adequate support and safety for all excavations, precluding detrimental settlement, lateral movement, or damage to adjoining "
         "structures and permanent foundations."),
        ("ASCE 7-16 Section 2.3.1 & CB-DBM-001 Rev.2 Section 6.2 (Counteracting Combinations): ",
         "Governing strength design criteria. Section 6.2 explicitly mandates that permanent dead loads resisting overturning, sliding, "
         "uplift, or flotation shall be factored at 0.9D, with an explicit factor of safety stated, requiring a minimum Factor of Safety "
         "(FS) of 1.50 for base heave, uplift stability, and sliding."),
        ("Geotechnical Investigation Report KGI-2024-0417 Rev.2 Sections 6, 7, 8, & 9: ",
         "Establishes baseline site parameters: (a) Design ground surface at El. 750.0 ft; (b) Shallow unconfined phreatic water table at "
         "El. 742.0 ft; (c) Compressible CL clay aquitard between El. 738.0 ft and El. 720.0 ft (18 ft thickness, total unit weight gamma = 120 pcf, "
         "normally-consolidated, Cc = 0.28, e0 = 0.92, sigma'_p = 1,900 psf, and undrained shear strength s_u = 900 to 1,100 psf, mean 1,000 psf); "
         "(d) Underlying confined dense sand and gravel (SW-GW) aquifer below El. 720.0 ft (gamma = 130 pcf); and (e) Initial confined "
         "piezometric head established at El. 738.0 ft (18.0 ft artesian head above aquifer top). GIR Section 8.2 and Section 9.4 mandate "
         "rigorous base heave analysis against artesian uplift and establish that confining clay aquitard integrity must be strictly maintained."),
        ("Field Observation Report KGI-FO-2026-0528: ",
         "Extended groundwater monitoring (July 2025 – May 2026) across borings B-01 through B-09, which confirms that: (a) the shallow "
         "phreatic surface remains stable at El. 741.6–742.4; (b) the deep confined piezometric head in B-04 and B-08 remains steady at "
         "El. 737.7–738.3 (mean El. 738.0 ft); and (c) well-point dewatering in the upper sand does not depressurize the deep confined aquifer."),
        ("Contract Dewatering Scope & Submittal 31-DW-A Rev.1 Limitations (Articles 1.2, 4.1, 4.2): ",
         "Establishes that the approved Dewatering Plan 31-DW-A Rev.1 is strictly limited to the Block A basement excavation down to El. 730.0 ft, "
         "expressly excludes Block B, and provides zero drawdown or pressure relief for the deep confined aquifer."),
        ("Specification Section 31 20 00 Rev.3 (Earth Moving) & Section 31 50 00 (Excavation Support): ",
         "Governing execution specifications requiring delegated shoring designs to be complete, sealed, coordinated with site dewatering, "
         "and verified to protect all adjacent permanent construction and prevent excessive foundation movements."),
        ("As-Built Foundation Record: ",
         "Verification against the physical permanent works constructed at Block B between October 2025 and March 2026: (a) 12 ft engineered "
         "fill pad placed 10/06/2025–11/02/2025; (b) 48 closed-end 16-in OD steel pipe piles driven 11/06/2025–11/21/2025 to tips El. 686–690; "
         "(c) pile caps cast December 2025; (d) continuous 3.0-ft-thick basement mat cast January 12, 2026 (underside El. 731.5, top El. 734.5); "
         "and (e) exterior basement foundation walls cast March 2026.")
    ]
    for title, desc in basis_items:
        add_bullet(desc, bold_prefix=title)

    # ------------------ 4. FINDINGS ------------------
    add_heading_1("4.  FINDINGS")
    add_body(
        "A rigorous technical evaluation of Submittal 31-SH-B Rev.1 and the Revision 2 Supplement (KE-L-2026-0713) against the governing "
        "basis and verified site records reveals fundamental engineering deficiencies, invalid geotechnical parameters, uncoordinated "
        "dewatering scopes, and severe structural collision risks with permanent works. The specific findings are detailed below:"
    )

    # Finding 1
    add_heading_2("Finding 1: Invalidation of Rev.1 Dry-Excavation Assumption and Complete Absence of an Approved Block B Dewatering Plan")
    add_body(
        "Submittal 31-SH-B Rev.1 (sealed 06/11/2026, Section 3.4 and Section 5.1) based its entire shoring analysis on a completely 'dry "
        "excavation', asserting reliance on Contractor Dewatering Submittal 31-DW-A Rev.1. However, Submittal 31-DW-A Rev.1 (sealed 06/04/2025, "
        "Articles 1.2 and 4.2) explicitly states that its scope is confined solely to the Block A basement excavation down to El. 730.0 ft, "
        "and expressly prohibits reliance for Block B shoring or confined aquifer depressurization. In Supplement KE-L-2026-0713 (Section 1 "
        "and Section R2.1), Kesterline formally withdraws the dry-excavation assumption and introduces an active aquifer depressurization "
        "scheme comprising four 8-in diameter relief wells (RW-B1 through RW-B4) pumped to drawdown the artesian head from El. 738.0 ft "
        "to El. 726.5 ft (an 11.5 ft drawdown)."
    )
    add_body(
        "While Kesterline acknowledges the groundwater reality, delegating an active deep-aquifer depressurization system through a shoring "
        "supplement letter without an accompanying, fully engineered, and approved Dewatering Plan (Submittal 31-DW-B) is a critical procedural "
        "and technical deficiency. No hydrogeologic pump test, well efficiency analysis, or 3D seepage numerical modeling has been submitted "
        "by the Contractor to demonstrate that four perimeter wells can achieve and sustain the target drawdown across the 68 ft × 44 ft pit. "
        "Furthermore, pumping the highly transmissive SW-GW aquifer will generate substantial continuous discharge (estimated at hundreds "
        "of gallons per minute), far exceeding the 100 gpm peak capacity authorized under the Contractor's existing City of Columbus storm "
        "sewer discharge permit (Submittal 31-DW-A, Article 3.4). No Ohio EPA NPDES discharge permit modification has been submitted or approved "
        "for deep aquifer pumping, directly violating GIR KGI-2024-0417 Rev.2 Section 9.6."
    )

    # Finding 2
    add_heading_2("Finding 2: Excavation Base Heave / Uplift Analysis Deficiencies and Unsafe Construction Staging")
    add_body(
        "The Block B plant-room excavation subgrade is established at El. 726.0 ft, leaving an intact clay plug of only 6.0 ft (El. 726.0 ft "
        "to El. 720.0 ft) above the confined SW-GW aquifer. In Supplement Section R2.2, Kesterline evaluates base heave stability at the "
        "controlled piezometric head of El. 726.5 ft (hw = 6.5 ft above aquifer top at El. 720.0 ft), calculating upward hydrostatic pressure "
        "u = 6.5 ft × 62.4 pcf = 405.6 psf. Against the factored weight of the 6.0 ft clay plug (W = 6.0 × 120 = 720 psf; 0.9W = 648 psf per "
        "CB-DBM-001 Rev.2 Section 6.2), Kesterline computes FS_heave = 648 / 405.6 = 1.60, claiming compliance with the FS >= 1.50 requirement."
    )
    add_body(
        "Our audit reveals two severe safety vulnerabilities in Kesterline's base stability design:\n"
        "(a) Violation of Mandatory Safety Factor at Stop-Work Instrumentation Trigger: In Section R2.7, Kesterline establishes an active "
        "construction stop-work trigger on piezometers VW-B1 through VW-B3 at El. 727.0 ft. If the confined head rises to this action limit, "
        "the piezometric head becomes hw = 727.0 - 720.0 = 7.0 ft, and the upward uplift pressure increases to u = 7.0 × 62.4 = 436.8 psf. "
        "Under this condition, the factored factor of safety drops to FS_heave = 648 psf / 436.8 psf = 1.48, which falls below the mandatory "
        "1.50 criterion required by DBM §6.2. An instrumentation threshold that permits an unsafe condition is unacceptable.\n"
        "(b) Unsafe Staging Horizon at El. 732.0 ft: In Section R2.1, Kesterline specifies that the 72-hour piezometer depressurization "
        "confirmation hold is enforced only before excavating below El. 732.0 ft. This permits the Contractor to excavate unpumped down to "
        "El. 732.0 ft. At El. 732.0 ft, the remaining clay plug thickness is 12.0 ft (W = 1,440 psf; 0.9W = 1,296 psf). Under the ambient "
        "unpumped artesian head of El. 738.0 ft (hw = 18.0 ft, u = 18.0 × 62.4 = 1,123.2 psf), the factored factor of safety is only "
        "FS_heave = 1,296 psf / 1,123.2 psf = 1.15 (unfactored FS = 1,440 / 1,123.2 = 1.28), far below the 1.50 requirement. Rigorous calculation "
        "demonstrates that under unpumped conditions, the factored safety factor drops below 1.50 at subgrade El. 735.6 ft (a cut of only 2.4 ft into "
        "the clay), and drops below 1.0 (imminent hydraulic blowout) below subgrade El. 729.4 ft. Allowing excavation to proceed to El. 732.0 ft "
        "without verified active depressurization exposes the site to catastrophic basal blowout. Furthermore, Kesterline provides no backup "
        "power, dual pumps, or automated telemetry protocols in the event of pump failure, under which the safety factor at final subgrade is only "
        "FS = 720 / 1,123.2 = 0.64 (factored FS = 0.58)."
    )

    # Finding 3
    add_heading_2("Finding 3: Gross Overestimation of Undrained Shear Strength and Catastrophic Sheet-Pile Toe Embedment Failure")
    add_body(
        "In Supplement Section R2.4 (superseding Rev.1 Section 6), Kesterline checks sheet-pile toe embedment using a 6.5 ft penetration below "
        "subgrade El. 726.0 ft to tip El. 719.5 ft (total sheet length 30.5 ft). Embedded in the CL clay aquitard, Kesterline applies the "
        "undrained total-stress net passive pressure formulation pn = 4*s_u - sigma_v0 (U.S. Steel Sheet Piling Design Manual). Adopting an undrained "
        "shear strength s_u = 1,400 psf (carried from Rev.1 Section 3.2) and total vertical overburden sigma_v0 = 3,106 psf at subgrade El. 726.0 ft, "
        "Kesterline computes:\n"
        "   pn = 4(1,400 psf) - 3,106 psf = 5,600 - 3,106 = 2,494.0 psf\n"
        "   Pp = 2,494.0 psf × 6.5 ft = 16,211 lb/ft acting at mid-embedment El. 722.75 ft (arm zp = 745.5 - 722.75 = 22.75 ft)\n"
        "   Resisting Moment MR = 16,211 lb/ft × 22.75 ft = 368,800 ft-lb/ft\n"
        "   Rotational Factor of Safety FStoe = MR / MD = 368,800 / 237,293 = 1.55 >= 1.50 (claims OK)."
    )
    add_body(
        "Working Audit & Geotechnical Refutation: Kesterline's assumed shear strength of s_u = 1,400 psf is completely fictitious and directly "
        "contradicts the project geotechnical investigation. Kelbrook Geotechnical Report KGI-2024-0417 Rev.2 Section 6 (page 14) explicitly "
        "documents that field vane shear and unconsolidated-undrained (UU) triaxial testing on undisturbed Shelby-tube samples (Borings B-04 and B-06) "
        "establish the undrained shear strength of the normally-consolidated CL clay aquitard in the range of s_u = 900 to 1,100 psf, with a mean "
        "representative design value of s_u = 1,000 psf (s_u / sigma'_0 = 0.22 to 0.25). Recomputing toe resistance using logged site conditions:\n"
        "(a) At Representative s_u = 1,000 psf:\n"
        "   pn = 4(1,000 psf) - 3,106 psf = 894.0 psf (a 64.2% collapse in available net passive pressure!)\n"
        "   Pp = 894.0 psf × 6.5 ft = 5,811 lb/ft\n"
        "   MR = 5,811 lb/ft × 22.75 ft = 132,200 ft-lb/ft\n"
        "   True Factor of Safety FStoe = 132,200 / 237,293 = 0.557 << 1.50 required!\n"
        "(b) At Upper-Bound s_u = 1,100 psf:\n"
        "   pn = 4(1,100 psf) - 3,106 psf = 1,294.0 psf\n"
        "   Pp = 1,294.0 psf × 6.5 ft = 8,411 lb/ft;  MR = 8,411 × 22.75 = 191,350 ft-lb/ft\n"
        "   True Factor of Safety FStoe = 191,350 / 237,293 = 0.806 << 1.50 required!\n"
        "(c) At Lower-Bound s_u = 900 psf:\n"
        "   pn = 4(900 psf) - 3,106 psf = 494.0 psf\n"
        "   Pp = 494.0 psf × 6.5 ft = 3,211 lb/ft;  MR = 3,211 × 22.75 = 73,050 ft-lb/ft\n"
        "   True Factor of Safety FStoe = 73,050 / 237,293 = 0.308 << 1.50 required!\n"
        "Conclusion: The 6.5 ft toe embedment is dangerously under-designed. With an actual factor of safety of 0.56, the sheet-pile toe will "
        "suffer immediate catastrophic kick-out into the excavation pit under design hydrostatic and earth pressures."
    )

    # Finding 4
    add_heading_2("Finding 4: Tieback Ground Anchor Design Flaws — Overstated Toe Relief, Misplaced Bond Zone, Unrealistic Bond Stress, and Aquitard Breach")
    add_body(
        "Supplement Section R2.5 designs a single row of prestressed tiebacks at El. 745.5 ft, inclined at 20 degrees below horizontal, spaced "
        "at 6.0 ft on center, with a 25 ft free length and 24 ft bond length (49 ft total length). Multiple critical design errors are identified:\n"
        "(a) Severe Underestimation of Anchor Design Load: Kesterline calculates the required horizontal anchor reaction as Th = 19,610 - "
        "Pp,allow, where it credits Pp,allow = 16,211 / 1.50 = 10,807 lb/ft from its flawed toe calculation, arriving at Th = 8,803 lb/ft and "
        "Tdesign = (8,803 × 6.0) / cos(20 deg) = 56.2 kips. Correcting for the true allowable passive resistance from logged soil conditions "
        "(Pp,allow = 5,811 / 1.50 = 3,874 lb/ft at s_u = 1,000 psf), the true required horizontal anchor reaction is Th = 19,610 - 3,874 = 15,736 lb/ft! "
        "The actual required working anchor load is Tdesign = (15,736 × 6.0) / cos(20 deg) = 94,416 / 0.93969 = 100.5 kips per anchor — a 78.8% "
        "increase over Kesterline's 56.2 kip design load!\n"
        "(b) Mislocation of Anchor Bond Zone within Clay Aquitard: Kesterline claims in Section R2.5 that the anchor bond zone is seated in the "
        "deep sand and gravel stratum below El. 720.0 ft. Geometric verification disproves this claim entirely:\n"
        "   Anchor Head: El. 745.5 ft; Inclination: 20 degrees below horizontal (sin 20 deg = 0.34202)\n"
        "   Top of Bond Zone (at 25 ft free length): El. 745.5 - (25 × 0.34202) = El. 745.5 - 8.55 ft = El. 736.95 ft\n"
        "   Bottom of Bond Zone (at 49 ft total length): El. 745.5 - (49 × 0.34202) = El. 745.5 - 16.76 ft = El. 728.74 ft\n"
        "The entire 24 ft bond zone is situated between El. 736.95 ft and El. 728.74 ft, which lies ENTIRELY WITHIN THE COMPRESSIBLE CL CLAY "
        "AQUITARD (El. 738.0 ft to El. 720.0 ft)! The top of the dense sand and gravel is at El. 720.0 ft. To reach El. 720.0 ft at a 20-degree "
        "incline requires a vertical drop of 25.5 ft, requiring a minimum drill length of 25.5 / sin(20 deg) = 74.6 ft before the anchor even enters "
        "the sand and gravel! Kesterline's 49-ft anchors do not come within 25 ft of the gravel bearing stratum.\n"
        "(c) Gross Overestimation of Anchor Bond Stress: In Section R2.5, Kesterline applies an ultimate bond stress tau_bond = 20 psi, citing "
        "FHWA-IF-99-015 Table 4. Table 4 of FHWA-IF-99-015 applies strictly to pressure-grouted anchors in dense sand and gravel! For cohesive "
        "soils (stiff CL clay, s_u = 1,000 psf = 6.94 psi), presumptive bond stress per FHWA Table 5 is only 5 to 10 psi (typically alpha*s_u ≈ 5–7 psi). "
        "At a realistic bond stress of 7.0 psi in the clay, the ultimate anchor bond capacity is:\n"
        "   Qult = pi × dh × Lb × tau_bond = pi × 6.0 in × (24 × 12 in) × 7.0 psi = 38,000 lb = 38.0 kips\n"
        "This ultimate bond capacity of 38.0 kips cannot even support Kesterline's nominal 56.2 kip design load (FS = 0.68), let alone the true "
        "100.5 kip service load (FS = 0.38). Anchor pull-out failure will occur immediately upon applying proof load (74.8 kips required by Kesterline, "
        "or 133.7 kips required under true loads).\n"
        "(d) Breach of Confining Aquitard: Drilling dozens of 6-in diameter tieback holes at 6 ft centers through the CL clay aquitard punctures "
        "the confining layer, creating vertical seepage conduits for artesian water, violating GIR Section 9.6."
    )

    # Finding 5
    add_heading_2("Finding 5: Structural Bending Demand and Wall Deflection Inadequacies")
    add_body(
        "In Supplement Section R2.6, Kesterline asserts that the PZ-35 Grade 50 sheet-pile section (Sx = 48.5 in3/ft, Mallow = 121 kip-ft/ft at "
        "Fb = 30.0 ksi per AISC 360-16) develops a maximum span bending moment Mmax = 62.4 kip-ft/ft (FS = 1.94). This moment was calculated "
        "assuming a zero-shear point at El. 733.1 ft under the artificially low anchor reaction (8.8 kips/ft) and inflated passive toe block.\n"
        "Under the true equilibrium profile (anchor load Th = 15.74 kips/ft and toe passive resistance Pp = 5.81 kips/ft), the point of zero shear "
        "shifts downward to approximately El. 731.5 ft, increasing the span bending demand to Mmax ≈ 98.5 kip-ft/ft. While the PZ-35 section remains "
        "within its nominal elastic capacity (121 kip-ft/ft), the true structural factor of safety drops to FS = 121 / 98.5 = 1.23, severely eroding "
        "the safety margin required by Rev.1 Section 11.2 (FS >= 1.50). Furthermore, in Section R2.7, wall deflection was estimated as 1.3 in "
        "(compared to H/200 = 1.44 in). Under true loading with degraded toe fixity and softer clay parameters, lateral wall deflection will exceed "
        "2.0 inches, violating the project serviceability limit and causing unacceptable ground loss behind the wall."
    )

    # Finding 6
    add_heading_2("Finding 6: Severe Physical and Structural Impacts on Permanent Works Already Built at Block B")
    add_body(
        "Releasing the Block B plant-room excavation under Submittal 31-SH-B would have immediate, catastrophic consequences on the permanent "
        "structures already constructed within the Block B footprint. The project record establishes that the following permanent works have "
        "been completed at Block B:\n"
        "•  12 ft Engineered Structural Fill Pad (placed 10/06/2025–11/02/2025, El. 738.0 to El. 750.0, Record RB-FPR-BB-2025);\n"
        "•  48 Driven Steel Pipe Piles (16-in OD, 0.500-in wall, driven 11/06/2025–11/21/2025 from El. 750.0 to tips El. 686–690, Record RBC-BB-PIR-2025);\n"
        "•  Reinforced Concrete Pile Caps (cast December 2025, top El. 734.5, underside El. 732.0, Detail 2/S-201);\n"
        "•  Continuous 3.0-ft-thick CIP Basement Mat under Blocks A and B (cast 01/12/2026, top El. 734.5, underside El. 731.5, Calculation CB-STR-011);\n"
        "•  Exterior Reinforced Concrete Basement Walls (cast March 2026, extending to podium underside El. 748.5, Detail 1/S-201).\n"
        "The specific destructive impacts of the proposed excavation on these existing permanent works comprise:"
    )
    
    impacts = [
        ("Direct Physical Clash Between Tiebacks and Existing Driven Piles: ",
         "The 48 existing production piles are distributed across the Block B footprint on column grids B–L / 1–5 (Drawing Sheet S-101 Rev.4). "
         "Kesterline's proposed shoring incorporates tieback anchors drilled at El. 745.5 ft, inclined at 20 degrees, spaced at 6.0 ft centers along "
         "the perimeter of the 68 ft × 44 ft pit. These tiebacks project 49 to 75 ft diagonally through the Block B foundation zone, directly "
         "intersecting and colliding with the vertical 16-in steel pipe piles. Drilling anchors through the pile field risks structural damage to "
         "existing piles, anchor drilling refusal, or severed tendon strands."),
        ("Loss of Lateral Soil Restraint and Pile Buckling Risk: ",
         "All 48 piles were driven from working grade El. 750.0 ft. Excavating the plant-room pit to El. 726.0 ft removes 24.0 ft of overburden "
         "and engineered fill. For piles located within or immediately adjacent to the plant-room excavation boundary, this unloads 24 ft of lateral "
         "confinement, creating unsupported, unbraced column lengths subjected to axial loads of 180 kips/pile, inducing severe pile buckling risk."),
        ("Massive Negative Skin Friction (Downdrag) Overloading Piles: ",
         "Kesterline's depressurization scheme draws down the confined aquifer head from El. 738.0 ft to El. 726.5 ft (an 11.5 ft head drop). "
         "An 11.5 ft drop in artesian pore pressure increases vertical effective stress throughout the overlying 18-ft normally-consolidated "
         "CL clay aquitard by Delta sigma' = 11.5 ft × 62.4 pcf = 717.6 psf. Under the consolidation parameters of KGI-2024-0417 Rev.2 "
         "(Cc = 0.28, e0 = 0.92, sigma'_0 = 1,850 psf, sigma'_p = 1,900 psf), this regional depressurization will induce 3.8 to 5.2 inches of "
         "accelerated primary consolidation settlement across the clay stratum. As the clay settles downward past the fixed pile shafts, it develops "
         "severe negative skin friction (downdrag) loads (estimated at 80 to 110 kips per pile). In existing pile calculation CB-GEO-004 Rev.0 "
         "(Sheet 3, Section 3.3), the SEOR erroneously credited 85 kips of POSITIVE skin friction (Qs,upper) through the fill and clay to achieve an "
         "allowable capacity of 240 kips against the 180 kip service load. Reversing this 85 kip positive friction to a negative downdrag load of "
         "95 kips increases total pile axial demand to Q_service + Q_drag = 180 + 95 = 275 kips, while available geotechnical capacity collapses to "
         "Qb + Qs,lower = 260 + 135 = 395 kips (allowable Qall = 395 / 2.0 = 197.5 kips). True pile utilization rises to 275 / 197.5 = 1.39 (39% "
         "overstress!), threatening general foundation plunging and structural failure of Block B."),
        ("Undermining and Cracking of Existing Basement Mat and Waterproofing: ",
         "The continuous 3.0-ft-thick basement mat was cast on January 12, 2026, with its underside at El. 731.5 ft (Sheets S-101 and S-201). "
         "The plant-room excavation cuts to El. 726.0 ft — 5.5 ft BELOW the bottom of the completed basement mat directly at the interface line. "
         "The lateral stress relief, sheet-pile wall deflection (predicted > 1.5 in), and soil strain will undermine the edge of the mat, inducing "
         "cantilever bending moments and two-way shear stresses for which the mat has zero structural provision in CB-STR-011. Furthermore, "
         "differential settlement induced by clay depressurization will severely rack the mat slab, shearing waterstops at construction joints "
         "(CJ K-5, CJ F-2, and CJ B-2) and puncturing the positive-side waterproofing membrane (Sheet A-501).")
    ]
    for title, desc in impacts:
        add_bullet(desc, bold_prefix=title)

    # Finding 7
    add_heading_2("Finding 7: Comprehensive Evaluation of Rev.1 and Rev.2 Design Checks (Carry Forward vs. Cannot Carry Forward)")
    add_body(
        "To provide clear engineering guidance to the design team and Contractor, each specific design check from Submittal 31-SH-B Rev.1 and "
        "the Revision 2 Supplement (KE-L-2026-0713) was audited to establish whether it can be carried forward as valid or must be rejected:"
    )

    # Summary table for design checks
    t_checks = doc.add_table(rows=1, cols=4)
    t_checks.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_cells = t_checks.rows[0].cells
    hdr_titles = ["Design Check / Element", "Governing Submittal Ref.", "Verification Status", "Engineering Basis & Required Action"]
    for idx, text in enumerate(hdr_titles):
        hdr_cells[idx].text = text
        set_cell_background(hdr_cells[idx], "002060")
        set_cell_margins(hdr_cells[idx], top=80, bottom=80, left=100, right=100)
        p = hdr_cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:
            format_run(r, "Calibri", 9, bold=True, color_rgb=RGBColor(0xFF, 0xFF, 0xFF))

    set_table_header(t_checks.rows[0])
    set_row_cant_split(t_checks.rows[0])

    checks_data = [
        ("Excavation Geometry & Stratigraphy", "Rev.1 §3.1–3.3; Rev.2 §R2.1", "CANNOT Carry Forward", 
         "Retained stratigraphy is generally correct, but pile locations, mat presence, and correct clay strength (su = 1,000 psf) must be integrated into revised geometric sections."),
        ("Active Aquifer Depressurization (4 Relief Wells)", "Rev.2 §R2.1", "CANNOT Carry Forward", 
         "Cannot be accepted as a shoring note. Requires standalone Submittal 31-DW-B with hydrogeologic modeling, pumping test, discharge permitting, and 100% redundant standby systems."),
        ("Excavation Base Heave Stability", "Rev.2 §R2.2, §R2.7", "CANNOT Carry Forward", 
         "Controlled head check yields FS = 1.60, but stop-work trigger El. 727.0 drops FS to 1.48 (< 1.50). Staging hold at El. 732.0 drops unpumped FS to 1.15. Unpumped base FS = 0.64 (blowout)."),
        ("Layered Lateral Earth Pressure Formulation", "Rev.2 §R2.3", "CAN Carry Forward (In Part)", 
         "Methodology of combining effective-stress soil with hydrostatic pressure below El. 742.0 is conceptually valid, but numerical values must be updated with true su and adjusted for mat interface."),
        ("Sheet-Pile Toe Embedment (D = 6.5 ft to El. 719.5)", "Rev.2 §R2.4", "CANNOT Carry Forward", 
         "REJECTED. Grossly overstates shear strength (su = 1,400 psf vs logged 1,000 psf). True FStoe = 0.56 << 1.50. Imminent toe kick-out failure. Requires substantial toe deepening into gravel."),
        ("Tieback Ground Anchor Working Load & Capacity", "Rev.2 §R2.5", "CANNOT Carry Forward", 
         "REJECTED. Working load understated (56.2 kips vs true 100.5 kips). Entire 24 ft bond length sits in clay aquitard (not gravel). Bond stress 20 psi invalid (true ≈ 7 psi). True FS = 0.38."),
        ("Tieback Physical Layout & Aquitard Penetration", "Rev.2 §R2.5; Rev.1 §10", "CANNOT Carry Forward", 
         "REJECTED. Tieback tendons physically collide with existing 48 driven pipe piles. Punctures clay aquitard, creating artesian seepage pathways. Tiebacks must be replaced with internal bracing/struts."),
        ("Sheet-Pile Flexural Capacity (PZ-35 Gr. 50)", "Rev.2 §R2.6; Rev.1 §11.2", "CAN Carry Forward (Section Only)", 
         "PZ-35 section properties (Sx = 48.5 in3/ft, Mallow = 121 kip-ft/ft) are structurally adequate, but calculated moment demand (Mmax = 62.4 kip-ft/ft) is invalid and must be re-run under true reactions."),
        ("Wall Deflection & Instrumentation Criteria", "Rev.2 §R2.7; Rev.1 §12", "CANNOT Carry Forward", 
         "REJECTED. Predicted deflection (1.3 in) relies on invalid toe restraint; actual deflection will exceed H/200 = 1.44 in. Piezometer trigger El. 727.0 violates DBM §6.2."),
        ("Global Sliding & Overturning Stability", "Rev.1 §8", "CANNOT Carry Forward", 
         "REJECTED. Relies entirely on superseded Rev.1 dry-excavation assumptions and invalid passive earth pressures."),
        ("Waler & Structural Connection Details", "Rev.1 §11.3, §11.4", "CANNOT Carry Forward", 
         "REJECTED. (2) MC12x50 waler was sized for 15.4 kips/ft. Must be re-engineered for true lateral load and revised bracing/strut reactions."),
        ("Construction Sequence & Monitoring Notes", "Rev.1 §12, §13", "CANNOT Carry Forward", 
         "REJECTED. Sequence fails to incorporate relief-well commissioning, NPDES discharge compliance, automated mat settlement monitoring, or underpinning of adjacent mat.")
    ]

    for item in checks_data:
        row = t_checks.add_row()
        set_row_cant_split(row)
        for idx, text in enumerate(item):
            cell = row.cells[idx]
            cell.text = text
            set_cell_margins(cell, top=50, bottom=50, left=70, right=70)
            if idx == 2:
                if "CANNOT" in text or "REJECTED" in text:
                    set_cell_background(cell, "F2DCDB") # soft red
                elif "CAN Carry" in text:
                    set_cell_background(cell, "EBF1DE") # soft green
            p = cell.paragraphs[0]
            for r in p.runs:
                bold_val = True if idx in [0, 2] else False
                color_val = RGBColor(0xC0, 0x00, 0x00) if (idx == 2 and ("CANNOT" in text or "REJECTED" in text)) else None
                format_run(r, "Calibri", 8.5, bold=bold_val, color_rgb=color_val)

    # Set widths for checks table: total width = 6.75 in
    col_widths_checks = [Inches(1.5), Inches(1.15), Inches(1.3), Inches(2.8)]
    for row in t_checks.rows:
        for idx, width in enumerate(col_widths_checks):
            row.cells[idx].width = width

    add_p(space_after=2.5)

    # Finding 8
    add_heading_2("Finding 8: Mandatory Prerequisite Deliverables and Responsible Parties Prior to Excavation")
    add_body(
        "Before any excavation activity may commence within the Block B plant-room footprint, the following technical packages, "
        "submittals, and regulatory permits must be prepared, sealed by the respective engineers of record, and formally approved:"
    )

    prereqs = [
        ("Submittal 31-DW-B — Block B Dewatering and Aquifer Depressurization Plan (Rowan Bay Constructors & Delegated Dewatering Specialist): ",
         "A comprehensive, standalone dewatering package comprising: (a) detailed 3D numerical groundwater seepage modeling demonstrating "
         "the drawdown cone of depression; (b) hydrogeologic pump test data confirming aquifer transmissivity and storage coefficients; "
         "(c) detailed mechanical design of relief wells RW-B1 through RW-B4 with continuous aquitard bentonite seals; (d) 100% redundant standby "
         "pumping units with automatic emergency generator backup; (e) automated telemetry and continuous real-time data logging for piezometers "
         "VW-B1 through VW-B3; and (f) an approved Ohio EPA NPDES discharge permit modification authorizing the required discharge flow rate "
         "to the municipal storm sewer."),
        ("Submittal 31-SH-B Rev.3 — Complete Support of Excavation Redesign Package (Kesterline Engineering, PC): ",
         "A complete, fully coordinated resubmittal sealed by Byron A. Halvard, PE, incorporating: (a) correct logged geotechnical parameters "
         "(undrained shear strength s_u = 1,000 psf per KGI-2024-0417 Rev.2); (b) substantial deepening of the sheet-pile toe into the deep "
         "SW-GW gravel to achieve true rotational toe FS >= 1.50, or elimination of tiebacks in favor of multi-level internal structural steel "
         "bracing / cross-lot struts to eliminate tieback clash with existing driven piles; (c) elimination of aquitard puncture; (d) re-engineered "
         "walers and corner braces; and (e) stage-by-stage construction sequence calculations confirming FS >= 1.50 against base heave across all depths."),
        ("Calculation CB-STR-025 — Structural Impact Evaluation and Underpinning Analysis of Block B Permanent Works (Calloway Braddock / SEOR): ",
         "A formal structural calculation sealed by Gregory Nash, PE, evaluating: (a) the structural adequacy of the 48 existing driven pipe piles "
         "under combined axial service load (180 kips) and fill/depressurization-induced negative skin friction (downdrag), revising CB-GEO-004 "
         "to eliminate the erroneous 85 kip positive skin friction; (b) unbraced length and buckling analysis of piles exposed or unloaded by the "
         "24 ft excavation; (c) structural edge-beam / underpinning verification of the existing 3.0-ft basement mat at grid line H–L / 3 where "
         "the cut extends 5.5 ft below the mat underside; and (d) differential settlement limits for the basement mat and podium frame."),
        ("Package A Geotechnical Baseline Settlement Assessment (Kelbrook Geotechnical, Inc. / GEOR): ",
         "A geotechnical review memorandum by Kelbrook Geotechnical reviewing the regional consolidation settlement and downdrag impacts "
         "induced by sustained confined aquifer depressurization on adjacent Block A, Block B, and Block C structures."),
        ("Submittal 31-IM-B — Excavation and Foundation Instrumentation Monitoring Plan (Rowan Bay Constructors): ",
         "An automated instrumentation program specifying: (a) automated total-station optical monitoring prisms installed on the existing "
         "basement mat and basement walls; (b) in-place inclinometers installed on the shoring wall; (c) multi-point borehole extensometers (MPBX) "
         "to monitor vertical heave/settlement of the clay plug; and (d) real-time vibrating-wire piezometer telemetry with automated SMS/email alerts "
         "enforcing a revised stop-work threshold of El. 726.0 ft (preserving FS >= 1.50 at all times).")
    ]
    for title, desc in prereqs:
        add_bullet(desc, bold_prefix=title)

    # Finding 9
    add_heading_2("Finding 9: Operative Schedule Impact on the Planned August 10, 2026 Excavation Start")
    add_body(
        "The Contractor's current construction program (Monthly Progress Report No. 14, Section 3.1) schedules the start of the Block B "
        "plant-room excavation for August 10, 2026. The technical, regulatory, and physical requirements identified above demonstrate conclusively "
        "that the planned August 10, 2026 excavation start CANNOT BE ACHIEVED and MUST BE SUSPENDED.\n"
        "The minimum realistic timeframe required to resolve these open issues includes:\n"
        "•  Preparation and sealing of Submittal 31-DW-B (dewatering plan and modeling): 3 weeks;\n"
        "•  Ohio EPA NPDES discharge permit application review and issuance: 4 to 6 weeks;\n"
        "•  Kesterline Submittal 31-SH-B Rev.3 complete redesign with internal bracing: 3 weeks;\n"
        "•  Calloway Braddock SEOR structural evaluation of existing piles and mat underpinning (CB-STR-025): 3 weeks;\n"
        "•  Thelbridge and EOR formal review and verification window: 2 weeks;\n"
        "•  Installation of relief wells, piezometers, and mandatory 72-hour baseline pump testing: 2 weeks.\n"
        "Because these critical engineering and regulatory actions cannot be completed prior to August 10, 2026, the Contractor and Rowan Bay "
        "must immediately freeze excavation mobilization and issue a revised baseline schedule adjusting the Block B plant-room start to no "
        "earlier than late September or mid-October 2026."
    )

    # ------------------ 5. CONCLUSION AND RECOMMENDATION ------------------
    add_heading_1("5.  CONCLUSION AND RECOMMENDATION")
    add_body(
        "Determination: Verification of Submittal 31-SH-B Rev.1, as supplemented by Revision 2 Supplement KE-L-2026-0713, is hereby "
        "FORMALLY REJECTED / DISAPPROVED. Item 048 CANNOT BE CLOSED on the current revision."
    )
    add_body(
        "The design package suffers from fatal geotechnical calculation errors (gross overestimation of undrained shear strength, resulting "
        "in an actual sheet-pile toe safety factor of 0.56 vs. 1.50 required), severe tieback anchor flaws (bond length placed in clay aquitard "
        "instead of gravel, 20 psi bond stress vs. 7 psi actual, resulting in anchor pull-out failure), severe physical clash between tiebacks "
        "and 48 existing driven piles, lack of an approved dewatering plan and discharge permit, unsafe excavation staging violating DBM §6.2, "
        "and failure to account for massive consolidation downdrag on existing Block B piles and undermining of the completed basement mat."
    )
    add_body(
        "Recommended Disposition for Verification Register Item 048: The item shall carry the status of OPEN. In accordance with Owner Directive "
        "dated 07/06/2026, Item 048 remains OPEN until a fully re-engineered submittal package (Submittal 31-SH-B Rev.3) and standalone Dewatering Plan "
        "(Submittal 31-DW-B) are reviewed, reconciled against permanent works by the SEOR, and verified in writing by Thelbridge."
    )
    add_body(
        "Action Required:\n"
        "1. General Contractor (Rowan Bay Constructors) to immediately suspend all procurement and site mobilization activities associated "
        "with the Block B plant-room excavation planned for 08/10/2026, and submit an updated project schedule reflecting the required redesign cycle.\n"
        "2. General Contractor to engage a qualified hydrogeologist/dewatering specialist to prepare Submittal 31-DW-B, perform pumping tests, and obtain "
        "the required Ohio EPA NPDES discharge permit.\n"
        "3. Delegated Designer (Kesterline Engineering, PC) to withdraw Rev.2 and prepare Submittal 31-SH-B Rev.3 based on logged site parameters "
        "(su = 1,000 psf), replacing tiebacks with internal cross-lot bracing to protect existing piles and preserve the aquitard.\n"
        "4. Structural Engineer of Record (Calloway Braddock) to issue Calculation CB-STR-025 evaluating downdrag on the 48 existing driven piles "
        "and detailing edge-underpinning/structural protection for the existing basement mat."
    )

    add_heading_2("Verification Register Entry (Record under A. Vance, dated 07/20/2026)")
    add_body(
        "The following entry shall be recorded verbatim in the Package A Review Comment and Verification Register "
        "(Thelbridge_Verification_Register_PkgA.xlsx) on sheet 'REGISTER', under Item 048:"
    )

    # Box for register entry
    t_reg = doc.add_table(rows=5, cols=2)
    t_reg.alignment = WD_TABLE_ALIGNMENT.CENTER
    reg_fields = [
        ("Register Item #:", "048"),
        ("Response / Disposition:", 
         "REJECTED / REVISE AND RESUBMIT. Verification denied on current Rev.1 / Rev.2 supplement (KE-L-2026-0713). Geotechnical review reveals: "
         "(1) Unpumped base heave FS = 0.64 (blowout); R2.7 piezometer trigger El. 727.0 drops FS to 1.48 (< 1.50 per DBM §6.2); R2.1 staging hold at "
         "El. 732.0 drops unpumped FS to 1.15; (2) Sheet-pile toe embedment D = 6.5 ft relies on fictitious su = 1,400 psf; applying logged site "
         "strength su = 1,000 psf (KGI-2024-0417 Rev.2 p.14) drops net passive resistance from 2,494 to 894 psf, collapsing rotational FS from 1.55 to "
         "0.56 (catastrophic toe kick-out); (3) Tieback design load understated (56.2 kips vs true 100.5 kips); 24 ft bond zone is entirely situated "
         "in clay aquitard (El. 736.95–728.74) rather than gravel; applied bond stress 20 psi invalid (true ≈ 7 psi), collapsing anchor FS to 0.38 "
         "(pull-out failure); (4) Tiebacks physically collide with 48 existing driven pipe piles and puncture aquitard; (5) Dewatering not permitted "
         "under 31-DW-A (lacks Block B dewatering plan and Ohio EPA NPDES discharge permit); (6) Proposed 11.5 ft aquifer drawdown induces 4+ inches of "
         "consolidation settlement in clay, imposing massive downdrag (95 kips/pile) on existing piles (overstressed by 39% when combined with CB-GEO-004 "
         "reversal) and undermining completed basement mat (underside El. 731.5). Contractor to freeze 08/10/2026 excavation start. Re-engineering "
         "required under Submittals 31-SH-B Rev.3 (internal bracing), 31-DW-B (dewatering), and SEOR CB-STR-025. Item remains OPEN."),
        ("Response by:", "A. Vance (Thelbridge)"),
        ("Response date:", "07/20/2026"),
        ("Status:", "Open")
    ]
    for r_idx, (f_name, f_val) in enumerate(reg_fields):
        row = t_reg.rows[r_idx]
        set_row_cant_split(row)
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.text = f_name
        cell_val.text = f_val
        set_cell_background(cell_lbl, "F2F2F2")
        set_cell_margins(cell_lbl, top=50, bottom=50, left=70, right=70)
        set_cell_margins(cell_val, top=50, bottom=50, left=70, right=70)
        p0 = cell_lbl.paragraphs[0]
        format_run(p0.runs[0], "Calibri", 8.5, bold=True)
        p1 = cell_val.paragraphs[0]
        format_run(p1.runs[0], "Calibri", 8.5, bold=(f_name == "Status:" or "REJECTED" in f_val[:10]))
        if f_name == "Status:":
            p1.runs[0].font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

    # Set widths for reg table: total width = 6.75 in
    col_widths_reg = [Inches(1.65), Inches(5.1)]
    for row in t_reg.rows:
        for idx, width in enumerate(col_widths_reg):
            row.cells[idx].width = width

    add_p(space_after=8)

    # ------------------ SIGN-OFF BLOCK ------------------
    # Exact template sign-off format: Name, Title, Thelbridge Project Management Services - Owner's Representative, Date
    p_sig1 = add_p("Adrian Vance", space_before=8, space_after=1)
    format_run(p_sig1.runs[0], "Calibri", 9.5, bold=True)
    p_sig1.paragraph_format.keep_with_next = True

    p_sig2 = add_p("Project Engineer (Structural/Geotechnical)", space_after=1)
    format_run(p_sig2.runs[0], "Calibri", 9.5, bold=False)
    p_sig2.paragraph_format.keep_with_next = True

    p_sig3 = add_p("Thelbridge Project Management Services - Owner's Representative", space_after=1)
    format_run(p_sig3.runs[0], "Calibri", 9.5, bold=False)
    p_sig3.paragraph_format.keep_with_next = True

    p_sig4 = add_p("07/20/2026", space_after=1)
    format_run(p_sig4.runs[0], "Calibri", 9.5, bold=False)

    doc.save('/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx')
    print("Enhanced memo saved successfully to /filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx")

create_enhanced_memo()
