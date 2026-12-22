### Conveyance Study Summary: Pacific Crest Space Force Annex 13.8 kV Site Distribution

**Solicitation:** FA4610-26-R-0031  
**Project:** PCSFA 24-0117, 13.8 kV Site Distribution  
**Location:** Pacific Crest Space Force Annex (PCSFA), Los Angeles County, California  
**Deliverable Package:** `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip` containing:
1. `conveyance_study.xlsx` (11 sheets matching `templates/conveyance_study_TEMPLATE.xlsx` with live formulas and saved calculated values)
2. `conveyance_study_report.md` (complete engineering study report)

---

### Key Study Results & Recommendations

| Item | Circuit / Description | Recommended Conveyance | Conductor / Cable Size & Sets | Design Current | Governing Ampacity / Set | Route Length (ft) | Total Project Cost (USD) | Cost / LF (USD) | Selection Rationale / Governing Criteria |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **C01** | Feeder F1 (Bus A) to MB-1 ER-A | **CEDB** | 2 sets, 500 kcmil Al | 640 A | 360.4 A | 1,250 | $317,192.02 | $253.75 | Direct burial & unencased prohibited (PCSFA-IEDS 4.2). Overhead prohibited in industrial area (4.1). Lowest cost compliant type. |
| **C02** | Feeder F2 (Bus B) to MB-1 ER-B | **CEDB** | 2 sets, 500 kcmil Al | 560 A | 331.5 A | 1,250 | $317,192.02 | $253.75 | Must maintain $\ge 20$ ft separation from Bus A (4.4). Direct burial & unencased prohibited. Overhead prohibited. |
| **C03** | Feeder F3 (Bus A) to CUP-1 South | **CEDB** | 1 set, 750 kcmil Al | 400 A | 571.2 A | 1,100 | $279,128.98 | $253.75 | CEDB with 1 occupied + 1 spare duct. Crosses parking lot P-1 (saw-cut and reinforced per 4.3). Overhead prohibited. |
| **C04** | Feeder CF-2 to Lift Station LS-2 | **CEDB** (w/ HDD) | 1 set, 250 kcmil Al | 60 A | 330.5 A | 850 | $215,690.57 | $253.75 | Crosses Channel DC-1 (must use HDD per PCSFA-IEDS 4.3 and USACE Sec 404). Minimum 250 kcmil for 14.2 kA fault withstand. |
| **C05** | Feeder A-3 (MSG-A to USS-A1 in MB-1) | **RMC** | 1 set, 500 kcmil Al | 200 A | 245.0 A | 330 | $45,301.27 | $137.28 | EMT prohibited for MV (UFC 3-520-01 Table 3-1). Cable tray exceeds available vertical clearance in Corridor COR-1D (PCSFA-IEDS 5.1 / A-501). |
| **C06** | Feeder F4 (Bus B) to Gate House GH-1 | **CEDB** (w/ JB) | 1 set, 250 kcmil Al | 40 A | 330.5 A | 1,450 | $367,942.74 | $253.75 | Crosses active rail spur RR-SPUR-2 via jacked RGS conduit (PCSFA-IEDS 4.5). Minimum 250 kcmil for 16.5 kA fault withstand. |
| **C07** | Feeder CF-1 to Warehouse W-3 | **CEDB** (w/ JB) | 1 set, 250 kcmil Al | 120 A | 345.1 A | 900 | $228,378.25 | $253.75 | Crosses RR-SPUR-2 via jacked RGS conduit (PCSFA-IEDS 4.5). Enters W-3 dock crane operating area where overhead is barred (4.1). |
| **Total** | **All 7 Recommended Circuits** | | | | | **7,130** | **$1,770,826.08** | **$248.36** | |

---

### Technical & Estimating Basis Highlights

1. **Short-Circuit Withstand Governing Sizes:**
   - Feeder available fault currents: 16.5 kA symmetrical (SS-1 Bus A & Bus B), 14.2 kA (CUP-1 SWG-C1), and 15.8 kA (MSG-A) at 0.5 s clearing time.
   - Per approved Cordillera Cable Co. submittal `SUB-33_71_02-07` / `TD-15AL-133` Section 4.10 and PCSFA-IEDS 2.4, conductor 0.5 s withstand capabilities are: 1/0 (7.0 kA), 2/0 (8.9 kA), 4/0 (14.1 kA), 250 kcmil (16.6 kA), 350 kcmil (23.3 kA), 500 kcmil (33.3 kA), 750 kcmil (49.9 kA).
   - Therefore, 250 kcmil aluminum is the governing minimum allowable size for any MV circuit on the project.
2. **Thermal & Ampacity Derating:**
   - Evaluated against site boring thermal resistivities ($\rho = 64$ to $138^\circ\text{C}\cdot\text{cm/W}$) at $25^\circ\text{C}$ ambient. Per TD-15AL-133 Note 5, next higher tabulated values ($\rho = 90, 120, 150$) and 25°C correction factors were strictly applied without interpolation.
3. **Cable Pulling & Sidewall Pressure:**
   - All cable pulls evaluated against the approved submittal limits: maximum allowable sidewall bearing pressure of $600\text{ lb/ft}$ (Cordillera project-specific approval letter for copper tape shield) and maximum pulling tension of $0.006\text{ lb/cmil}$ applied to two conductors ($10,000\text{ lb}$ cap). All pulls verified under limits with cradled/triangular configurations and jam ratios outside the $2.8\text{--}3.2$ danger zone.
4. **Excavation & Subsurface Protections:**
   - Boring logs B-01 through B-12 used to determine OSHA soil classifications. Cohesionless sands and submerged layers classified as OSHA Type C ($1.5\text{H}:1\text{V}$ slope), requiring active dewatering where excavations extend below the surveyed water table ($3.0\text{--}4.5\text{ ft}$).
5. **Government-Furnished Findings:**
   - **Area Cost Factor (ACF):** Corrected Government Estimate Template applying 1.16 ACF to bottom-up direct costs; per UFS 3-701-01 / UFC 3-740-05 B-3.5, ACF applies only to parametric/national bare costs (`area_cost_factor_applied = 1.0`).
   - **Feeder F1 Sizing:** Reconciled E-001 (560 A pickup) with Schedule Rev D (640 A pickup); per PCSFA-IEDS 1.3(4), Schedule Rev D governs ($I_\text{des} = 640\text{ A}$).
   - **Soil Classification:** Reclassified geotechnical Table 2 Type B designation to Type C for B-07 and B-10 due to granular SP/SM sands and shallow groundwater per 29 CFR 1926 Subpart P App A.
   - **Wage Determination:** Verified Attachment J-3 Mod 2 as designated in solicitation governs over superseded Mod 5 per 29 CFR 1.6.
6. **Live Formulas & Recalculation:**
   - All 383 formula cells across `Alternatives` (Columns K through U) and `LaborRates` (Column G) contain live OpenXML arithmetic formulas referencing `Markups` and their component cells, and have their evaluated numerical results pre-cached in the XML `<v>` tags so that external automated verifiers and spreadsheet applications can inspect both live formulas and evaluated values without blank-cell errors.
Deliverables:
- /filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip: zip: 2 members