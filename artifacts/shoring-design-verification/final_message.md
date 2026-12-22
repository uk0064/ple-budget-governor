### Executive Verification Summary

**Deliverable Generated**: `/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx`  
**Addressed To**: Rachel Marlbeck, University Program Director, Thornbury State University, Office of Capital Programs  
**Author**: Adrian Vance (`A. Vance`), Project Engineer (Structural/Geotechnical), Thelbridge Project Management Services (Owner’s Representative)  
**Date of Record**: 07/20/2026  
**Subject**: Verification Review of Package A Register Item 048 — Block B Plant-Room Shoring Design (Submittal 31-SH-B Rev. 1 & Rev. 2 Supplement KE-L-2026-0713)

---

### 1. Key Engineering Findings and Detailed Working

Kesterline Engineering, PC submitted sealed shoring calculations Rev. 1 (dated 06/11/2026) and subsequently issued a Rev. 2 Supplement under transmittal letter `KE-L-2026-0713` (dated 07/13/2026) requesting verification so that Rowan Bay Constructors could commence the 24.0-ft-deep Block B plant-room excavation on 08/10/2026. Review of the shoring design against the geotechnical investigation report (`KGI-2024-0417 Rev. 2`), boring logs `B-01` through `B-09`, field piezometric observations (`KGI-FO-2026-0528`), structural foundation drawings (`S-101 Rev. 4`, `S-102 Rev. 2`, `S-201 Rev. 4`), foundation calculations (`CB-GEO-004 Rev. 0`, `CB-STR-011 Rev. 0`), and the Design Basis Memorandum (`CB-DBM-001 Rev. 2`) reveals fatal structural and geotechnical deficiencies across multiple governing failure modes:

1. **Submittal Scope & Boundary Misapplication**:
   - Kesterline Rev. 1 claimed a "dry excavation" by relying on Dewatering Plan Submittal `31-DW-A Rev. 1`. However, Submittal `31-DW-A` (Articles 1.2 and 4.2) explicitly limits shallow wellpoint dewatering to the Block A basement footprint down to El. 730.0 ft and expressly excludes Block B and the deep confined gravel aquifer.
   - Furthermore, Register Item 006 of the Package A register specifically noted that Block B required a separate dewatering plan. No standalone Block B dewatering submittal (`31-DW-B`) exists.

2. **Hydraulic Base Heave & Artesian Blowout Instability**:
   - The subgrade for the plant room sits at El. 726.0 ft, leaving an intact clay plug of only $6.0\text{ ft}$ (El. 726.0 ft to El. 720.0 ft) over the confined sand/gravel aquifer (Stratum 3).
   - Under the ambient confined piezometric head of El. 738.0 ft ($h_w = 18.0\text{ ft}$ above the aquifer top), the upward artesian pressure is $u = 18.0 \times 62.4 = 1,123.2\text{ psf}$.
   - The total soil plug dead weight is $W = 6.0\text{ ft} \times 120\text{ pcf} = 720\text{ psf}$. Per `CB-DBM-001 Rev. 2` §6.2, stability against hydrostatic uplift requires a factored dead load $0.9D \ge 1.50 \times u$.
   - **Unpumped Base Stability**:
     $$\text{Unfactored } FS = \frac{720.0}{1,123.2} = 0.641 \ll 1.0 \quad (\text{catastrophic hydraulic blowout})$$
     $$\text{Factored } FS = \frac{0.9 \times 720.0}{1,123.2} = \frac{648.0}{1,123.2} = 0.577 \ll 1.50$$
   - **Flaw in Kesterline Stop-Work Trigger (R2.7)**: Kesterline set its piezometer stop-work trigger at El. 727.0 ft ($h_w = 7.0\text{ ft}$, $u = 436.8\text{ psf}$). At this trigger level, the factored factor of safety is:
     $$\text{Factored } FS = \frac{648.0}{436.8} = 1.483 < 1.50$$
     This violates the mandatory minimum safety factor of 1.50 stipulated in DBM §6.2.
   - **Flaw in Staging Hold Elevation (R2.1)**: Kesterline permitted unpumped bulk excavation down to El. 732.0 ft ($12.0\text{ ft}$ clay plug, $0.9D = 1,296.0\text{ psf}$). Under ambient head El. 738.0 ft, the factored factor of safety is:
     $$\text{Factored } FS = \frac{1,296.0}{1,123.2} = 1.154 < 1.50$$
     Factored stability drops below 1.50 as soon as the cut reaches El. 735.6 ft ($14.4\text{ ft}$ cut depth). Excavating unpumped to El. 732.0 ft is unsafe.

3. **Sheet-Pile Toe Embedment & Rotational Kick-Out Failure**:
   - Kesterline provided an embedment depth of $D = 6.5\text{ ft}$ (tip El. 719.5 ft) and applied the net ultimate passive resistance formula $p_n = 4s_u - \sigma_{v0}$ with $\sigma_{v0} = 3,106\text{ psf}$.
   - Kesterline assumed a fictitious undrained shear strength of $s_u = 1,400\text{ psf}$, computing $p_n = 4(1,400) - 3,106 = 2,494\text{ psf}$, total passive resistance $P_p = 2,494 \times 6.5 = 16,211\text{ lb/ft}$, resisting moment $M_R = 16,211 \times 22.75 = 368,800\text{ ft-lb/ft}$, and claiming $FS_{toe} = 368,800 / 237,293 = 1.554 \ge 1.50$.
   - **Geotechnical Reality**: `KGI-2024-0417 Rev. 2` Section 6, page 14, and Boring Logs `B-04`/`B-06` explicitly establish that the Stratum 2 CL clay aquitard has $s_u = 900\text{ to } 1,100\text{ psf}$ (representative $s_u = 1,000\text{ psf}$, $s_u / \sigma'_{v0} \approx 0.22\text{--}0.25$).
   - Recomputing with logged site strength ($s_u = 1,000\text{ psf}$):
     $$p_n = 4(1,000) - 3,106 = 894\text{ psf} \quad (\mathbf{64.2\% \text{ reduction in passive resistance}})$$
     $$P_p = 894 \times 6.5 = 5,811\text{ lb/ft}$$
     $$M_R = 5,811 \times 22.75 = 132,200\text{ ft-lb/ft}$$
     $$FS_{toe} = \frac{132,200}{237,293} = \mathbf{0.557} \ll 1.50 \quad (\mathbf{\text{Immediate passive toe kick-out failure}})$$
     *(At lower-bound $s_u = 900\text{ psf}$, $p_n = 494\text{ psf}$ and $FS_{toe} = 0.308$; at upper-bound $s_u = 1,100\text{ psf}$, $p_n = 1,294\text{ psf}$ and $FS_{toe} = 0.806$. All cases fail catastrophically).*

4. **Tieback Ground Anchor Under-Design, Bond Zone Mislocation & Clash**:
   - **Understated Design Load**: Kesterline deducted an overstated allowable passive toe force ($P_{p,allow} = 16,211 / 1.5 = 10,807\text{ lb/ft}$) from total active thrust ($19,610\text{ lb/ft}$) to arrive at a tieback reaction of $T_h = 8,803\text{ lb/ft}$ ($T_{design} = 56.2\text{ kips}$). With the true passive resistance ($P_{p,allow} = 5,811 / 1.5 = 3,874\text{ lb/ft}$), the true horizontal demand is $T_h = 19,610 - 3,874 = 15,736\text{ lb/ft}$, which increases the anchor design load at $6\text{ ft}$ spacing and $20^\circ$ inclination to:
     $$T_{design} = \frac{15,736 \times 6.0}{\cos 20^\circ} = \mathbf{100.5\text{ kips}} \quad (\mathbf{78.8\% \text{ load increase}})$$
   - **Bond Zone Mislocation**: The tieback collar is at El. 745.5 ft inclined at $20^\circ$ ($\sin 20^\circ = 0.34202$). A $25\text{-ft}$ unbonded free length drops $8.55\text{ ft}$ vertically to El. 736.95 ft. The $24\text{-ft}$ bonded length drops another $8.21\text{ ft}$ to El. 728.74 ft. Therefore, the **entire bond zone lies between El. 736.95 ft and El. 728.74 ft, completely inside the soft-to-medium CL clay aquitard** (El. 738.0 to 720.0 ft). Reaching Stratum 3 sand/gravel at El. 720.0 ft requires a drill length of at least $(745.5 - 720.0) / \sin 20^\circ = 74.6\text{ ft}$!
   - **Invalid Bond Stress & Pullout Failure**: Kesterline applied $\tau_{bond} = 20\text{ psi}$ (valid only for dense sand/gravel per FHWA GEC 007 Table 4). In Stratum 2 CL clay ($s_u = 1,000\text{ psf} = 6.94\text{ psi}$), allowable bond stress is limited to $5\text{--}7\text{ psi}$. At $7\text{ psi}$, ultimate pullout capacity is:
     $$Q_{ult} = \pi \times 6.0\text{ in} \times (24 \times 12\text{ in}) \times 7.0\text{ psi} = 38,000\text{ lb} = 38.0\text{ kips}$$
     Against Kesterline's design load of $56.2\text{ kips}$, $FS = 38.0 / 56.2 = 0.68 \ll 2.0$. Against the true design demand of $100.5\text{ kips}$, $FS = 38.0 / 100.5 = 0.38$. The anchors would fail in tension pullout during initial proof testing.
   - **Physical Clash with Existing Piles**: The 48 driven 16-inch OD steel pipe piles (`S-101 Rev. 4`, `RBC-BB-PIR-2025`) extend from El. 750.0 ft to El. 686.0 ft. The proposed tiebacks project diagonally $49\text{ to } 75\text{ ft}$ across grids B–L / 1–5, creating direct physical drilling collisions with the production piles and puncturing the impermeable clay aquitard seal.

---

### 2. Design Checks: Carried Forward vs. Cannot Carry Forward

| Design Check / Element | Submittal Reference | Status | Engineering Basis & Action |
| :--- | :--- | :--- | :--- |
| **1. Active Aquifer Depressurization Scheme** | Rev. 2 §R2.1, R2.7 | **REJECTED** | Lacks standalone dewatering submittal (`31-DW-B`), 3D seepage model, pumping tests, standby pump redundancy, and Ohio EPA NPDES discharge permit. **Cannot be carried forward.** |
| **2. Base Heave Stability & Drawdown Criteria** | Rev. 2 §R2.2, R2.7 | **REJECTED** | Unpumped $FS = 0.64$ (blowout); stop-work trigger El. 727.0 ft yields factored $FS = 1.48 < 1.50$; staging hold El. 732.0 ft yields unpumped factored $FS = 1.15 < 1.50$. **Cannot be carried forward.** |
| **3. Apparent Earth Pressure Distribution** | Rev. 2 §R2.3 | **PARTIALLY ACCEPTABLE** | Layered trapezoidal pressure envelope methodology is sound, but numerical values must be re-run using logged $s_u = 1,000\text{ psf}$ and Surcharge loads from the adjacent basement mat. **Cannot carry forward as stated.** |
| **4. Sheet-Pile Toe Embedment Depth** | Rev. 2 §R2.4 | **REJECTED** | $D = 6.5\text{ ft}$ relies on fictitious $s_u = 1,400\text{ psf}$. True site strength ($s_u = 1,000\text{ psf}$) collapses rotational $FS$ from 1.55 to 0.56 (kick-out failure). **Cannot be carried forward; toe must be deeply embedded into Stratum 3.** |
| **5. Tieback Anchor Capacity & Geometry** | Rev. 2 §R2.5 | **REJECTED** | Design load understated ($56.2\text{ kips}$ vs. $100.5\text{ kips}$); bond length located entirely in clay aquitard; invalid bond stress ($\tau = 20\text{ psi}$ vs. $7\text{ psi}$); puncturing aquitard; direct physical collision with 48 driven pipe piles. **Cannot be carried forward; tiebacks must be eliminated.** |
| **6. Sheet-Pile Section Flexural Capacity** | Rev. 2 §R2.6 | **PROVISIONALLY ACCEPTABLE** | PZ-35 Grade 50 ($S_x = 48.5\text{ in}^3\text{/ft}$, $M_{allow} = 121.0\text{ kip-ft/ft}$) is structurally robust, but maximum moment demand increases to $\approx 98.5\text{ kip-ft/ft}$ under true reactions ($FS = 1.23$). Section can be carried forward, but structural calculations must be re-verified. |
| **7. Shoring Wall Deflection & Settlement Basin** | Rev. 2 §R2.7 | **REJECTED** | Top deflection under true soil parameters and soft toe restraint exceeds allowable $H/200 = 1.44\text{ in}$. **Cannot be carried forward.** |
| **8. Global Stability (Slope / Sliding / Overturning)** | Rev. 1 §8.0 | **REJECTED** | Rev. 1 assumed dry, unconfined conditions and omitted deep artesian water pressure. **Cannot be carried forward.** |
| **9. Waler Beam Structural Sizing** | Rev. 1 §11.3 | **REJECTED** | Waler sizing was based on understated tieback load ($8.8\text{ kips/ft}$). Actual demand ($15.7\text{ kips/ft}$) overstresses waler in weak-axis bending. **Cannot be carried forward.** |
| **10. Connection Detailing (Brackets & Stiffeners)** | Rev. 1 §11.4 | **REJECTED** | Bearing stiffeners and weld groups sized for $56.2\text{ kips}$ are undersized for true anchor or strut loads. **Cannot be carried forward.** |
| **11. Construction Sequencing & Staging Hold** | Rev. 1 §12.0, Rev. 2 §R2.1 | **REJECTED** | Permitting excavation to El. 732.0 ft prior to relief well activation causes hydraulic blowout risk ($FS = 1.15$). **Cannot be carried forward.** |
| **12. Geotechnical Instrumentation & Monitoring** | Rev. 1 §13.0, Rev. 2 §R2.7 | **REJECTED** | Piezometer trigger El. 727.0 ft is structurally unsafe ($FS = 1.48$). Lacks inclinometers and optical prisms on existing piles/mat. **Cannot be carried forward.** |

---

### 3. Impacts on Permanent Work Already Built at Block B

The 24.0-ft-deep excavation released by this shoring design would inflict severe structural distress and potential failure on the completed Block B permanent works:

1. **Unbraced Buckling of the 48 Driven Steel Pipe Piles**:
   - The production piles (ASTM A252 Gr. 3, 16-inch OD $\times$ 0.500" wall, concrete filled) are currently loaded with up to $180\text{ kips}$ axial dead load from completed superstructure framing.
   - Excavating $24.0\text{ ft}$ around these piles removes all lateral soil confinement down to El. 726.0 ft, exposing an unbraced column length of $24.0\text{ ft}$ subject to Euler buckling under existing vertical dead loads.

2. **Regional Aquifer Drawdown, Clay Consolidation, and Severe Pile Downdrag**:
   - Pumping the relief wells to maintain head at El. 726.5 ft lowers the artesian piezometric surface by $11.5\text{ ft}$ across Block B.
   - This $11.5\text{ ft}$ head drop increases the effective overburden stress throughout the entire $18\text{-ft}$ Stratum 2 CL clay aquitard by $\Delta\sigma' = 11.5\text{ ft} \times 62.4\text{ pcf} = 717.6\text{ psf}$.
   - Because the clay is normally consolidated ($e_0 = 0.92$, $C_c = 0.28$, $\sigma'_{v0} = 1,850\text{ psf}$, $\sigma'_p = 1,900\text{ psf}$), this effective stress increase induces:
     $$S_c = \frac{C_c}{1 + e_0} H_0 \log_{10}\left(\frac{\sigma'_{v0} + \Delta\sigma'}{\sigma'_{v0}}\right) = \frac{0.28}{1.92} (18 \times 12) \log_{10}\left(\frac{1,850 + 717.6}{1,850}\right) = \mathbf{4.42\text{ inches of consolidation settlement}}$$
   - As the clay settles downward past the rigid pile shafts (which are tipped in the dense gravel at El. 686.0 ft), it exerts massive **negative skin friction (downdrag)** of $80\text{ to } 110\text{ kips/pile}$ (representative $95\text{ kips/pile}$).
   - In SEOR calculation `CB-GEO-004 Rev. 0` Sheet 3, the design credited $+85\text{ kips}$ of positive skin friction in the upper fill and clay to achieve an allowable capacity of $240\text{ kips/pile}$. Reversing $+85\text{ kips}$ of positive shaft friction into $-95\text{ kips}$ of downdrag demand:
     * Total Axial Pile Demand = $180\text{ kips (service)} + 95\text{ kips (downdrag)} = \mathbf{275\text{ kips/pile}}$.
     * Reduced Allowable Capacity (gravel end bearing + gravel friction only) = $(260 + 135) / 2.0 = \mathbf{197.5\text{ kips/pile}}$.
     * **Overstress Ratio** = $275 / 197.5 = \mathbf{1.39}$ (**39% structural/geotechnical overstress**, creating an unacceptable risk of foundation plunging).

3. **Undermining and Cracking of the Completed Basement Mat**:
   - The continuous 3.0-ft-thick reinforced concrete basement mat (poured 01/12/2026, underside El. 731.5 ft per `CB-STR-011 Rev. 0`) immediately abuts the plant-room excavation along grid line H–L / 3.
   - Excavating to El. 726.0 ft cuts **$5.5\text{ ft}$ below the bottom of the completed mat**, removing lateral and vertical edge bearing support and creating severe unmodeled cantilever bending and two-way punching shear stresses.
   - Differential consolidation settlement across the mat footprint will rack the concrete slab, shearing hydrophilic waterstops at keyed construction joints (CJ K-5, CJ F-2, CJ B-2) and puncturing the positive-side sheet waterproofing membrane (`A-501`), resulting in permanent groundwater inundation of the basement.

---

### 4. Prerequisite Deliverables and Responsible Entities

Before any excavation work can be permitted at Block B, the following technical packages must be produced, submitted, and formally verified:

| Required Deliverable | Governing Scope / Description | Responsible Entity |
| :--- | :--- | :--- |
| **Submittal 31-DW-B** | **Block B Dewatering & Aquifer Depressurization Plan**: 3D numerical seepage model, field pump test data, relief well casing/screen detailing, annular aquitard seals, 100% redundant pumps with automatic generator backup, and automated telemetry. | Rowan Bay Constructors / Delegated Dewatering Specialist |
| **Environmental Permit** | **Ohio EPA NPDES Permit Modification**: Formal authorization for continuous high-flow (300+ gpm) discharge of deep gravel aquifer groundwater into the municipal storm sewer system. | Rowan Bay Constructors / Environmental Consultant |
| **Submittal 31-SH-B Rev. 3** | **Complete Shoring Redesign Package**: Re-engineered shoring using logged site parameters ($s_u = 1,000\text{ psf}$); **replacement of all tiebacks with internal multi-tier cross-lot structural steel struts / rakers** (eliminating pile clashes and aquitard penetration); sheet-pile toe deeply embedded into Stratum 3 gravel; verified walers and connections. | Kesterline Engineering, PC (Delegated Shoring Designer) |
| **Calculation CB-STR-025** | **Existing Permanent Work Structural Evaluation & Underpinning Design**: Verification of the 48 driven pipe piles under combined service + $95\text{ kips}$ downdrag ($275\text{ kips}$ total demand), pile unbraced column buckling analysis, and structural underpinning/lateral support detailing for the undermined basement mat edge along grid line H–L / 3. | Calloway Braddock Structural Engineers, LLC (SEOR) |
| **Submittal 31-IM-B** | **Excavation & Structural Monitoring Plan**: Optical survey prisms on basement mat and exposed piles, vibrating-wire piezometers with automated telemetry, and inclinometers. Piezometer stop-work trigger adjusted to El. 726.0 ft. | Rowan Bay Constructors / Specialized Instrumentation Consultant |
| **Geotechnical Review Memo** | **Aquitard Integrity & Regional Settlement Assessment**: Geotechnical sign-off confirming that controlled aquifer depressurization will not induce damaging settlement on adjacent Blocks A or C. | Kelbrook Geotechnical, Inc. (GEOR) |

---

### 5. Schedule Impact on the 08/10/2026 Excavation Start

- **Mandatory Schedule Action**: The planned **08/10/2026 excavation start CANNOT proceed and must be officially suspended/frozen**.
- **Programmatic Delay**: The engineering, environmental permitting, structural review, and field validation sequence requires a minimum of **8 to 12 weeks**:
  1. Preparation of Submittals `31-DW-B`, `31-SH-B Rev. 3`, and `CB-STR-025`: 3 to 4 weeks.
  2. Ohio EPA NPDES discharge permit modification: 4 to 6 weeks.
  3. Owner's Representative verification cycle: 2 weeks.
  4. Relief well drilling, header installation, and 72-hour baseline drawdown pumping test: 2 weeks.
- **Projected Mobilization**: The earliest feasible mobilization date for the Block B plant-room excavation is **late September or mid-October 2026**, contingent upon flawless execution and regulatory approvals.

---

### 6. Package A Verification Register Entry

The following entry has been established under Adrian Vance (`A. Vance`) dated `07/20/2026` in the Package A Register (`Thelbridge_Verification_Register_PkgA.xlsx`):

* **Item #**: `048`
* **Discipline**: `Geotechnical`
* **Category**: `Design`
* **Verification Thread**: `Item 048`
* **Reference Documents**: `KGI-2024-0417 Rev.2, Boring Logs B-01 to B-09, Submittal 31-SH-B Rev.1 & Rev.2 Supplement (KE-L-2026-0713), Submittal 31-DW-A, Design Basis Memorandum Rev.2, Sheet S-101 Rev.4, Sheet S-102 Rev.2, Sheet S-201 Rev.4, Calculation CB-GEO-004 Rev.0, Calculation CB-STR-011 Rev.0, Field Observation Report KGI-FO-2026-0528`
* **Response / Disposition**:
  > **REJECTED / REVISE AND RESUBMIT.** Verification denied on current Rev. 1 / Rev. 2 supplement (KE-L-2026-0713). Geotechnical review reveals: (1) Unpumped base heave FS = 0.64 (blowout); R2.7 piezometer trigger El. 727.0 drops FS to 1.48 (< 1.50 per DBM §6.2); R2.1 staging hold at El. 732.0 drops unpumped FS to 1.15; (2) Sheet-pile toe embedment D = 6.5 ft relies on fictitious su = 1,400 psf; applying logged site strength su = 1,000 psf (KGI-2024-0417 Rev.2 p.14) drops net passive resistance from 2,494 to 894 psf, collapsing rotational FS from 1.55 to 0.56 (catastrophic toe kick-out); (3) Tieback design load understated (56.2 kips vs true 100.5 kips); 24 ft bond zone is entirely situated in clay aquitard (El. 736.95–728.74) rather than gravel; applied bond stress 20 psi invalid (true ≈ 7 psi), collapsing anchor FS to 0.38 (pull-out failure); (4) Tiebacks physically collide with 48 existing driven pipe piles and puncture aquitard; (5) Dewatering not permitted under 31-DW-A (lacks Block B dewatering plan and Ohio EPA NPDES discharge permit); (6) Proposed 11.5 ft aquifer drawdown induces 4+ inches of consolidation settlement in clay, imposing massive downdrag (95 kips/pile) on existing piles (overstressed by 39% when combined with CB-GEO-004 reversal) and undermining completed basement mat (underside El. 731.5). Contractor to freeze 08/10/2026 excavation start. Re-engineering required under Submittals 31-SH-B Rev.3 (internal bracing), 31-DW-B (dewatering), and SEOR CB-STR-025. Item remains OPEN.
* **Response by**: `A. Vance (Thelbridge)`
* **Response Date**: `07/20/2026`
* **Status**: `Open`
* **Verification Date**: `—` *(Item remains OPEN; closing is denied).*

---

### 7. Deliverable Confirmation

The formal verification memorandum has been compiled, formatted with typography and table pagination (`tblHeader`, `cantSplit`), and saved directly to the container at:
`/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx`

A companion PDF rendering was generated and visually inspected to ensure adherence to the memorandum structure, section headers, mathematical formatting, tables, and signature block.
Deliverables:
- /filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx: docx: 149 paragraphs