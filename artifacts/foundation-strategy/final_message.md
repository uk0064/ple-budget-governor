# Cattail Run Data Campus — Phase 1 Foundation Strategy & Engineering Submission

**Deliverable Archive Path**: `/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`

The submission archive contains exactly the six required files at the archive root:
1. `foundation_geometry.json` — The Revit foundation geometry parameter file adhering strictly to the owner's BIM parameter standard (`AV-CR-2604_BIM_parameter_standard.md`).
2. `ground_improvement_plan.json` — The ground-improvement execution plan detailing rig mobilisation, pad assignments, stiffness moduli, treatment depths, and verification testing.
3. `foundation_schedule.xlsx` — The 36-foundation schedule populated on the owner's Excel template (`AV-CR-2604_foundation_schedule_TEMPLATE.xlsx`).
4. `foundation_feasibility_matrix.md` — The technical feasibility, structural/geotechnical demand-capacity evaluations, shear wall stability checks, and economic comparison matrix for all six pads.
5. `constraint_register.xlsx` — The register of 34 live governing requirements on the owner's template (`constraint_register_template.xlsx`), citing exact live clauses and tables without superseded padding.
6. `design_basis.md` — The comprehensive basis of design opening with the conforming fenced ` ```json ` block followed by the technical narrative.

---

### Executive Summary of Key Results & Campus Programme Strategy

#### 1. Climate Normals, Frost Depth & Bearing Elevation
- **Air-Freezing Index (AFI)**: Evaluated at NOAA NCEI cooperative station USC00444909 (Lincoln, VA). The governing 1981–2010 normals (`NOAA_NCEI_AFI_1981-2010_rtp_tavg_afzndx.txt`) establish a 100-year AFI of **556 °F-days**, which supersedes the 1951–1980 normal (416 °F-days) and exceeds the 500 °F-day threshold.
- **Frost Depth & Bearing Surface**: Per Loudoun County AHJ Amendment 3 (LC-BD-26-0774), foundations where 100-yr AFI > 500 °F-days must bear at least **42 in (3.5 ft)** below finished grade.
- **Bearing Elevation**: With finished floor at EL 100.00 ft, all 36 foundations share a single uniform bearing elevation of **EL 96.50 ft** bearing directly in **Stratum I**.
- **Groundwater & Dewatering**: Piezometer levels range from 8.0 ft to 21.0 ft below grade, well below the 3.5 ft excavation level; dewatering days = 0 across all pads.

#### 2. Concrete Durability & Pad Exposure Classes
Concrete mixtures were assigned per ASTM C1580, UFGS 03 30 00, and ACI 318 using available ready-mix strengths (3000, 4000, 4500, 5000 psi):
- **CR-P1**: $SO_4 = 0.14\%$ $\rightarrow$ Class S1, F1, W1, C1 $\rightarrow$ $f'_c = 4,000\text{ psi}$, $\max(w/cm) = 0.50$.
- **CR-P2**: $SO_4 = 0.23\%$ $\rightarrow$ Class S2, F1, W1, C1 $\rightarrow$ $f'_c = 4,500\text{ psi}$, $\max(w/cm) = 0.45$.
- **CR-P3**: $SO_4 = 0.07\%$ $\rightarrow$ Class S0, F1, W1, C1 $\rightarrow$ $f'_c = 4,000\text{ psi}$, $\max(w/cm) = 0.50$.
- **CR-P4**: $SO_4 = 0.11\%$ $\rightarrow$ Class S1, F1, W1, C1 $\rightarrow$ $f'_c = 4,000\text{ psi}$, $\max(w/cm) = 0.50$.
- **CR-P5**: $SO_4 = 0.05\%$ + de-icing apron $\rightarrow$ Class S0, F3, W1, C1 $\rightarrow$ $f'_c = 5,000\text{ psi}$, $\max(w/cm) = 0.40$.
- **CR-P6**: $SO_4 = 0.26\%$ $\rightarrow$ Class S2, F1, W1, C1 $\rightarrow$ $f'_c = 4,500\text{ psi}$, $\max(w/cm) = 0.45$.

#### 3. Bearing Factors of Safety & Tolerable Movement Criteria
- Applied factors of safety per UFC 3-220-01 Table 2-3:
  - **CR-P1, CR-P2, CR-P3, CR-P6** (Light Industrial / Public): $FS = 3.5$.
  - **CR-P4** (Office / Administration): $FS = 3.0$.
  - **CR-P5** (Warehouse / Logistics): $FS = 2.5$.
- Tolerable movement limits per UFC 3-220-01 para 2-4.7.1:
  - Total settlement: $s_{tot} \le 1.00\text{ in}$ (achieved $\le 0.842\text{ in}$ across all foundations).
  - Angular distortion: $\Delta s / L_{span} \le 1/500 = 0.0020$ (strictly satisfied across all five spans on every pad, including the critical 5.0-ft span between F5 and W1).

#### 4. Ground Improvement Parameters & Subcontractor Constraints
- Subcontractor: Kettleridge Ground Systems LLC (Proposal KGS-26-0917).
- Technology: Rammed Aggregate Piers, $d_p = 30\text{ in}$ ($A_p = 4.909\text{ sq ft}$), $n_s = 10.0$ (FHWA GEC 13 rigid footing stress partitioning).
- Minimum area replacement ratio $R_a \ge 0.33$ maintained on all improved units ($33.2\% \le R_a \le 40.9\%$).
- Design top-of-pier stress $q_g \le 18,000\text{ psf}$ strictly satisfied ($q_g \le 16,880\text{ psf}$).
- Pier treatment depths $D_p$ set in whole feet (8.0 to 11.0 ft), penetrating Stratum I into dense Stratum II.
- Subcontractor scheduling constraint: **Each mobilised rig can serve AT MOST 2 building pads**.

#### 5. Rig Optimization & Campus Programme Decisions
- **CR-P1, CR-P2, CR-P6 (`IMPROVED_SPREAD`)**: Deep, compressible Stratum I causes unimproved spread footings to settle between 2.3 and 3.1 inches, violating UFC 3-220-01 limits. Ground improvement is technically mandatory. Sizing improved footings achieves compliance and saves significant excavation/concrete costs.
- **CR-P3 & CR-P5 (`SPREAD`)**: Shallow, stiff Stratum I underlain by dense sand allows spread footings to easily meet total settlement ($s_{tot} \le 0.746\text{ in}$ on P3, $\le 0.453\text{ in}$ on P5) and angular distortion limits. Mobilising an additional rig for these pads would cost $40,000 plus pier installation costs without engineering need. Spread footings are technically compliant and save over $51,000 across both pads.
- **CR-P4 (`IMPROVED_SPREAD`)**: Lighter column loads allow spread footings to theoretically satisfy $1.0\text{ in}$, but require huge footprints costing $52,090. Because two rigs are already mobilised for CR-P1, CR-P2, and CR-P6, Rig 2 has available capacity to serve CR-P4 at **$0.00 incremental mobilisation cost**. Improving CR-P4 reduces footing footprints, concrete, and excavation, costing only $38,210—yielding a direct campus net savings of **$13,880.00**.
- **Campus Programme**:
  - **Rigs Mobilised**: **2 rigs** ($80,000.00 total mobilisation cost).
  - **Rig Assignments**: `RIG-1` serves `CR-P1` and `CR-P2`; `RIG-2` serves `CR-P4` and `CR-P6`.
  - **Programme Utilization**: Exactly 2 pads per rig (100% capacity utilization with zero idle mobilisation).
  - **Pads Improved**: `CR-P1`, `CR-P2`, `CR-P4`, `CR-P6` (4 pads improved, 2 pads spread).

#### 6. Continuous Shear Wall (W1) Stability
- **Sliding ($0.6D + W$)**: Base friction $\delta = 2/3 \phi' = 17.33^\circ$ ($\tan\delta = 0.3121$). Sliding factor of safety ranges from **2.56 to 2.82** (exceeding minimum $FS \ge 2.0$).
- **Overturning / Middle-Third ($D + L + W$)**: Resultant eccentricity $e$ ranges from $0.460\text{ ft}$ to $0.493\text{ ft}$, well within the middle-third kern limit $L/6 = 4.00\text{ ft}$ (overturning ratios $0.115$ to $0.123 \ll 1.0$).
- **Net Uplift ($0.6D + W$)**: Resisting dead weight $0.6(D + W_{ftg} + W_{soil})$ exceeds net wind uplift with safety factors from **3.03 to 3.33** (exceeding minimum $FS \ge 1.5$).

#### 7. Structural Design Conformance
- All footing thicknesses dimensioned strictly on the 3-in grid ($18\text{ in} \le t \le 42\text{ in}$, effective depth $d = t - 4\text{ in}$), satisfying both two-way punching shear and one-way beam shear with $\phi = 0.75$ per EM 1110-2-2104 / ACI 318.
- Flexural reinforcement designed using Grade 60 rebar, strictly satisfying the minimum shrinkage and temperature ratio $\rho \ge 0.0018$ and providing full moment capacity under factored load combinations ($1.2D + 1.6L$).
Deliverables:
- /filesystem/dc_structural__foundation_strategy__blind/output/submission.zip: zip: 6 members