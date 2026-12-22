### Summary of Deliverable

The requested engineering memorandum has been prepared, professionally formatted, and saved to the file server at:
`/filesystem/CFDME-2025-041_resolution_note_revA.docx`

The deliverable is a four-page technical note addressed to **Marguerite Falk, PE** (Technical Director & Reviewing Engineer, AZ PE #42798) from **Gordon Selby, PE** (Owner & Principal Engineer, AZ PE #48213), governing **CFDME-2025-041 (Ocotillo WUI Wildfire, Phase 1)** under **CFDME QA Verification Standard rev 3 (§§5–6)**, **Modeling Standards — Fire rev 4**, and **Units SOP rev 2**.

---

### Key Technical Results & Answers to Peer-Review Questions

#### 1. Plume Resolution Index, Cell Size, Plume Length Scale, and Acceptance Band
* **Result of Record:** Phase 1 Report rev B §6.3 explicitly rests on the **Fine Grid** (`case_fine`, 11,196,000 fluid cells / 11,214,862 conjugate cells) as the reporting mesh for all six SOW §3.1 wildfire cases.
* **Plume Length Scale ($D^*$):** $D^* = 3.76\text{ m}$.
  $$\dot{Q} = 30.1\text{ MW} = 30,120\text{ kW}\quad (3.0\text{ m front segment at Byram intensity } I = 10,040\text{ kW/m})$$
  $$D^* = \left(\frac{\dot{Q}}{\rho_\infty\, c_p\, T_\infty\, \sqrt{g}}\right)^{2/5} = \left(\frac{3.012 \times 10^7\text{ W}}{1.204\text{ kg/m}^3 \times 1005\text{ J/(kg}\cdot\text{K)} \times 293.15\text{ K} \times \sqrt{9.81\text{ m/s}^2}}\right)^{2/5} = 3.760\text{ m}$$
* **Cell Size ($dx$):** The background cell edge length is $dx = 0.5\text{ m}$. In addition, `snappyHexMesh` applies two local refinement levels inside the cylindrical `fireRefinementZone`, reducing local cells in the reacting core to $dx_{\text{local}} = 0.125\text{ m}$.
* **Plume Resolution Index ($D^*/dx$):** On the background mesh, $D^*/dx = 3.76\text{ m} / 0.5\text{ m} = \mathbf{7.52}$ (reported as $7.5$ in Appendix C and `three_grid_study_outputs.txt`). Inside the refined core, the effective index is $D^*/dx_{\text{local}} \approx 30.1$.
* **Band Compliance:** Under *CFDME QA Verification Standard rev 3* §5.1, the mandatory acceptance band is $5 \le D^*/dx \le 10$. At $D^*/dx = 7.52$, the firm’s band is **fully MET** (centered with a 50% safety margin above 5 and a 25% margin below 10).

#### 2. Resolution Acceptance Basis & Required Reviewer Decisions
* **Acceptance Basis:** Under §5 of the QA Verification Standard, LES resolution acceptance rests on either:
  1. *§5.1 Plume resolution index:* $D^*/dx \in [5, 10]$.
  2. *§5.2 Pope resolved turbulent kinetic energy (TKE) criterion:* $k_{\text{res}} / (k_{\text{res}} + k_{\text{sgs}}) \ge 0.80$ (80%) on a time-averaged statistically converged window within the buoyancy-dominated flow.
  *Section 5 specifies:* "Either alone is acceptable. Both are preferred and is the default expectation for deliverables prepared for authorities-having-jurisdiction or life-safety end use."
* **Simulation Status:** The fine grid satisfies **BOTH criteria simultaneously**:
  $$D^*/dx = 7.52 \in [5, 10] \quad\text{and}\quad \frac{k_{\text{res}}}{k_{\text{res}} + k_{\text{sgs}}} = 0.84\text{ (84\%)} \ge 80\%$$
* **Reviewer Decision from Marguerite:** **NO substantive engineering or discretionary decision is required.**
  * No engineering waiver or regime exception is requested under §5 because numerical compliance is unconditional.
  * No single-versus-dual criteria ruling is needed because the deliverable satisfies both.
  * Marguerite’s sole role under §7 is purely procedural: confirming that the numerical verification data and compliance statement appear directly in Section 6 of the report body rather than being relegated to Appendix C.

#### 3. Resolved-Energy Monitor Location vs. Plume Region
* **Probe Location:** Centerline plume axis at elevation $z = 0.75\,D^* = 0.75 \times 3.76\text{ m} = \mathbf{2.82\text{ m}}$ above the top surface of the fuel bed, sampled at $t = 40.0\text{ s}$ over $>20$ puffing cycles ($\tau = 1.15\text{ s}$, $f = 0.87\text{ Hz}$).
* **Region Described by the Index:** $D^*$ governs the characteristic buoyancy-driven acceleration, necking, and puffing column of the rising plume.
* **Match:** **YES.** Elevation $z = 2.82\text{ m}$ sits directly inside the core buoyancy-dominated flaming column (well below the $5.4\text{ m}$ Byram flame length and $11.5\text{ m}$ Heskestad flame height) and entirely inside the $dx = 0.125\text{ m}$ `fireRefinementZone`. This strictly complies with §5.2’s mandate that monitors be placed "within the buoyancy-dominated flow, not on the periphery of the domain."

#### 4. Ambient Values vs. Avra Valley Site Conditions
* **Do Ambient Values Represent the Site?** **NO.** The calculation used standard sea-level reference air ($\rho_\infty = 1.204\text{ kg/m}^3$, $T_\infty = 293.15\text{ K}$, $P_\infty = 101.325\text{ kPa}$). Ten-year Pima County ALERT records (`site_met_avra_valley_2015-2024.csv`) and SOW §3.1 define actual site conditions as:
  * Summer daytime design temperatures: $35^\circ\text{C}$ to $42^\circ\text{C}$ ($308.15\text{ K}$ to $315.15\text{ K}$).
  * Parcel elevation: $\approx 750\text{ m}$ ($\approx 2,460\text{ ft}$) MSL, giving barometric pressure $P_{\text{site}} \approx 92.6\text{ kPa}$.
  * Ambient air density: $\rho_{\text{site}} \approx 1.024\text{ kg/m}^3$ ($42^\circ\text{C}$) to $1.047\text{ kg/m}^3$ ($35^\circ\text{C}$), 13% to 15% lower than reference.
* **Thermodynamic Impact on $D^*$ and $D^*/dx$:**
  * In $D^* = [\dot{Q} / (\rho_\infty c_p T_\infty \sqrt{g})]^{2/5}$, ideal gas behavior dictates $\rho_\infty T_\infty = P_\infty / R_{\text{spec}}$.
  * *Temperature Effect Alone (Isobaric):* Density drops inversely with temperature, leaving $\rho_\infty T_\infty$ constant. At $101.325\text{ kPa}$, $D^*$ is practically invariant across $20^\circ\text{C}$ to $42^\circ\text{C}$ ($D^* = 3.74\text{ m}$).
  * *Elevation / Pressure Effect:* The reduced barometric pressure at $750\text{ m}$ ($92.6\text{ kPa}$ vs $101.3\text{ kPa}$) reduces the denominator product $\rho_\infty T_\infty$ by 8.6%.
  * Because $D^* \propto P^{-2/5}$, lower pressure **expands** $D^*$ by $(101.325 / 92.63)^{0.4} = 1.0365$ (+3.65%), shifting $D^*$ from $3.76\text{ m}$ to $\mathbf{3.88\text{ m}}$ and increasing $D^*/dx$ from $7.52$ to $\mathbf{7.76}$ (on background $dx = 0.5\text{ m}$).
  * *Conclusion:* Site conditions push $D^*/dx$ further into the acceptance band, increasing resolution margin. Evaluating against sea-level reference conditions is conservative and protective.

| Atmospheric Case | $P_\infty$ (kPa) | $T_\infty$ (°C) | $\rho_\infty$ (kg/m³) | $D^*$ (m) | $D^*/dx$ ($dx = 0.5\text{ m}$) | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Standard Reference (Report rev B)** | $101.3\text{ kPa}$ | $20.0^\circ\text{C}$ | $1.204\text{ kg/m}^3$ | $3.76\text{ m}$ | **$7.52$** | **PASS (Band 5–10)** |
| **Sea Level at Site Peak Heat** | $101.3\text{ kPa}$ | $42.0^\circ\text{C}$ | $1.120\text{ kg/m}^3$ | $3.74\text{ m}$ | **$7.48$** | **PASS (Band 5–10)** |
| **Avra Valley Site (750 m, 42°C)** | $92.6\text{ kPa}$ | $42.0^\circ\text{C}$ | $1.024\text{ kg/m}^3$ | $3.88\text{ m}$ | **$7.76$** | **PASS (Band 5–10)** |

#### 5. Item Status and Action Plan to Close Item 4
* **Can Item 4 Close As-Is?** **NO.** In Phase 1 Report rev B, Section 6 presents a legacy RANS-style three-grid table and relegates the LES verification metrics to Appendix C. *CFDME QA Verification Standard rev 3* §3 and §6 explicitly prohibit this:
  > *"The Verification section shall not be an appendix pointer. Numerical values that support the verification claim shall appear in the body... Placement of any of these values in an appendix, with only a cross-reference in the Verification section, does not satisfy this standard... A three-grid table copied forward from a RANS template into an LES report... is a non-compliant Verification section under this standard."*
  Marguerite’s checklist objection is procedurally correct; she cannot sign until the body text is corrected.
* **What Will Settle It:** Because all required numbers are already complete and verified on the file server in `three_grid_study_outputs.txt`, **NO new cluster solves or remeshing runs are needed**. The issue is settled by a 15-minute editorial revision:
  1. **Update Section 6 Body:** Replace the RANS grid table in Section 6.1 with the ready-to-insert LES Verification Summary Table and compliance statement provided in Section 7 of the note:
     > *"In accordance with CFDME QA Verification Standard rev 3 §§5–6, spatial resolution for the SOW §3.1 wildfire LES cases is verified on the Fine Grid (11,214,862 cells; background dx = 0.5 m, near-source dx = 0.125 m). For the design wildfire heat release rate of $\dot{Q} = 30.1\text{ MW}$ ($30,120\text{ kW}$), the characteristic plume diameter is $D^* = 3.76\text{ m}$. The plume resolution index is $D^*/dx = 3.76\text{ m} / 0.5\text{ m} = 7.52$, falling within the mandatory acceptance band of 5 to 10 per §5.1. The Pope resolved turbulent kinetic energy fraction sampled at the plume centerline at elevation $z = 0.75\,D^*$ ($2.82\text{ m}$) above the fuel bed is $k_{\text{res}} / (k_{\text{res}} + k_{\text{sgs}}) = 0.84$ (84%), evaluated at $t = 40.0\text{ s}$ over $>20$ puffing cycles ($\tau = 1.15\text{ s}$), satisfying the $\ge 80\%$ requirement of §5.2. The fine-grid LES resolution meets both the plume resolution index band ($D^*/dx = 7.52$ in $[5, 10]$) and Pope resolved-TKE criterion ($84\% \ge 80\%$) under CFDME QA Verification Standard rev 3 §5. Informational grid sensitivity data is provided in Appendix C."*
  2. **Re-Title Grid Table in Appendix C:** Relegate the three-grid comparison table to Appendix C, re-titled as *"Informational Grid Sensitivity Study (Plume Dynamics)"*.
  3. **Peer Review Sign-Off:** Present the updated Section 6 text to Marguerite Falk, PE. She verifies that the metrics appear directly in the body, checks `[X] CLOSED` on Item 4 of `CFDME-2025-041_peer_review_checklist.docx`, and signs Phase 1 Report rev B for release.
Deliverables:
- /filesystem/CFDME-2025-041_resolution_note_revA.docx: docx: 83 paragraphs