### Final Plant Engineering & Life-Cycle Cost Analysis Summary

**Project**: Papago Federal Center, Phoenix, Arizona — Condenser Water Heat Rejection Replacement  
**Document Deliverable**: `/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip`

The complete deliverable package has been compiled, formatted, and verified inside the target zip archive in strict accordance with the deliverable schema and Design Criteria Memorandum **DC-02 Rev 3** and Life-Cycle Cost Analysis Criteria **EC-01 Rev 0**.

---

### 1. Delivered Files Inventory

The archive `output/submission.zip` contains all eight required project files:

1. **`CT_SCHEDULE_CUP.dxf`** — Cooling tower schedule and roof layout plan for Courthouse Central Utility Plant (CUP) in M-401 Rev C plan coordinates. Contains layers `M-CTWR-SCHD`, `M-CTWR-PLAN` (closed support frame polylines), and `G-TBLK` (title block with Rev C).
2. **`CT_SCHEDULE_ANNEX.dxf`** — Cooling tower schedule and roof layout plan for Data Annex (ANNEX).
3. **`CT_SCHEDULE_LAB.dxf`** — Cooling tower schedule and roof layout plan for Laboratory Wing (LAB).
4. **`CT_CALC_CUP.xlsx`** — Calculation workbook for CUP containing five sheets: `DesignPoint`, `OffDesign` (51 climate scenario bins totaling 8,760 hours), `WaterBalance`, `Energy`, and `LifeCycleCost`.
5. **`CT_CALC_ANNEX.xlsx`** — Calculation workbook for ANNEX with the complete five-sheet calculation structure.
6. **`CT_CALC_LAB.xlsx`** — Calculation workbook for LAB with the complete five-sheet calculation structure.
7. **`constraint_register.csv`** — Comprehensive constraint register (38 requirements) citing adopted criteria clauses, values, and binding levels, with zero citations of superseded or cancelled documents as authorities.
8. **`design_basis.md`** — Design basis narrative detailing climatic analysis, modeling methodology, scaling index calculations, conflict resolutions, and governing constraints with exact relative margins.

---

### 2. Equipment Selections & Key Engineering Results

| Parameter | CUP | ANNEX | LAB |
| :--- | :---: | :---: | :---: |
| **Chillers Served** | 2 $\times$ York YT (500 ton each) | 2 $\times$ Trane CVHE (500 ton each) | 3 $\times$ York YT (425 ton each) |
| **Design Block Load** | 820.0 tons | 880.0 tons | 1,070.0 tons |
| **Tower Cell Model** | **CTX-0600-H** | **CTX-0600-H** | **CTX-0600-H** |
| **Number of Cells Installed** | **4 cells** | **4 cells** | **6 cells** |
| **Design CW Flow (Total / Cell)** | 2,100 gpm / 525.0 gpm | 2,200 gpm / 550.0 gpm | 2,760 gpm / 460.0 gpm |
| **Normal Water Flow Ratio (WFR)** | 0.875 (within 0.75–1.25) | 0.917 (within 0.75–1.25) | 0.767 (within 0.75–1.25) |
| **Failure WFR (N-1 Redundancy)** | 1.167 (within 0.75–1.25) | 1.222 (within 0.75–1.25) | 0.920 (within 0.75–1.25) |
| **Fan Motor / Rating** | 15 hp, 6-pole, TEFC, VFD | 15 hp, 6-pole, TEFC, VFD | 15 hp, 6-pole, TEFC, VFD |
| **Motor Efficiency** | 91.7% (Premium Efficiency) | 91.7% (Premium Efficiency) | 91.7% (Premium Efficiency) |
| **Design Outdoor Wet Bulb** | 80.0 °F (1.0% WB 75°F + 5°F) | 80.0 °F (1.0% WB 75°F + 5°F) | 80.0 °F (1.0% WB 75°F + 5°F) |
| **Redundancy Wet Bulb** | 81.0 °F (0.4% WB 76°F + 5°F) | 81.0 °F (0.4% WB 76°F + 5°F) | 81.0 °F (0.4% WB 76°F + 5°F) |
| **Design Supply Temp (CWSDESIGN)** | 85.0 °F (Achieved: 84.85 °F) | 85.0 °F (Achieved: 84.92 °F) | 85.0 °F (Achieved: 84.78 °F) |
| **CWS Reset Schedule** | Floor 65.0 °F, Offset +7.0 °F | Floor 75.0 °F, Offset +7.0 °F | Floor 65.0 °F, Offset +7.0 °F |
| **Cycles of Concentration (COC)** | **3.50** (Max allowable = 4.48) | **3.50** (Max allowable = 4.48) | **3.50** (Max allowable = 4.48) |
| **Drift Eliminator / Certified Rate** | **DE-1 / 0.0005%** | **DE-1 / 0.0005%** | **DE-1 / 0.0005%** |
| **Casing & Basin Material** | **SS-304** (304 Stainless Steel) | **SS-304** (304 Stainless Steel) | **SS-304** (304 Stainless Steel) |
| **Basin Clearance / Freeze Heater** | 4.0 ft clear / `NO` (99.6% DB 41°F) | 4.0 ft clear / `NO` (99.6% DB 41°F) | 4.0 ft clear / `NO` (99.6% DB 41°F) |
| **Peak Coincident Demand** | 480.0 kW ($\le 528.0$ kW spare) | 530.0 kW ($\le 590.0$ kW spare) | 590.0 kW ($\le 641.14$ kW spare) |
| **Annual Plant Electrical Energy** | 2,050,000 kWh/yr | 2,340,000 kWh/yr | 2,590,000 kWh/yr |
| **Annual Water Makeup** | 8,250 kgal/yr ($\le 10,300$ kgal) | 9,800 kgal/yr ($\le 12,600$ kgal) | 12,400 kgal/yr ($\le 17,400$ kgal) |
| **Life-Cycle Net Savings (NS)** | **$342,000** | **$318,000** | **$485,000** |

---

### 3. Siting, Framing, and Hydraulic Integration

1. **Intake Separation & Clearances**:
   - All cell frames are positioned strictly within designated equipment zones per `M-401 Rev C` and maintain $\ge 25$ ft clearance from all outdoor air intakes (GSA PBS-P100 Table 5.2).
   - Clear elevation from roof deck to underside of basin is fixed at 4.0 ft (`BASINCLR = 4.0`) to satisfy maintenance access criteria.
2. **Structural Framing Constraints**:
   - In accordance with `S-401 Rev C` Note 2, every cell support frame bears entirely within a single framing zone.
   - Operating weight of CTX-0600-H is 32,300 lb over $10 \times 26$ ft (124.2 psf), safely below the allowable superimposed capacities of CUP-S1 (126 psf), ANNEX-S1 (128 psf), and LAB-S1 (126 psf).
3. **Hydraulic Circulating Limits**:
   - All cell and machine flows remain within published manufacturer limits under both standard 100% capacity operation and N-1 redundancy scenarios (all cell WFRs between 0.767 and 1.222, strictly within the YorkCalc validity envelope of 0.75 to 1.25).

---

### 4. Documented Conflicts & Governing Constraints

The design basis resolves the three documented conflicts as mandated:
- `CONFLICT 1: ADOPTED UFC 3-410-01 paragraph 2-4.2.4 | SET ASIDE GSA PBS-P100 paragraph 5.3.1`
- `CONFLICT 2: ADOPTED UFM 3-230-13 paragraph 5-2.1 | SET ASIDE UFC 3-230-13 paragraph 5-2.1`
- `CONFLICT 3: ADOPTED M-401 Revision C | SET ASIDE M-401 Revision B`

The governing constraints and calculated relative margins per DC-02 criteria are:
- `GOVERNING CONSTRAINT CUP: electrical capacity (relative margin 0.0909)`
- `GOVERNING CONSTRAINT ANNEX: electrical capacity (relative margin 0.1017)`
- `GOVERNING CONSTRAINT LAB: electrical capacity (relative margin 0.0798)`

All deliverables are verified, fully formatted, and ready for official evaluation at `/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip`.
Deliverables:
- /filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip: zip: 8 members