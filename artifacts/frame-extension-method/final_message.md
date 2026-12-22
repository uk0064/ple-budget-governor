# Construction Method Package: 3-Lift RC Frame Extension Over Occupied Ground Floor

The complete construction method package and temporary works design for the three-lift reinforced concrete frame extension over an occupied ground floor have been developed, verified against all governing project and OSHA standards, and packaged into the required deliverables.

---

### Deliverable Locations

The primary deliverable archive is located at:
* `/filesystem/field_eng__constructability_4d__blind/output/submission.zip`

The constituent verified deliverables are also present in `/filesystem/field_eng__constructability_4d__blind/output/`:
1. `construction_sequence.csv` (294 activities covering all 42 zone-lifts)
2. `stability_check.csv` (42 zone-lift lateral stability assessments)
3. `occupancy_report.csv` (42 zone-lift occupancy, shoring, crane, and laydown summaries)
4. `temporary_works.json` (comprehensive engineering data for falsework, reshores, scaffolds, bracing, and crane logistics)
5. `constraint_register.csv` (69 genuine, in-force project and OSHA requirements)
6. `method_note.md` (1,191-word engineering method statement and technical basis)

---

### Key Technical Results & Performance Summary

#### 1. Programme & 4D Construction Sequence
* **Project Completion**: Day **196**, finishing **54 days ahead** of the 250-day contract completion milestone (TWP-09 cl. 3.3).
* **Precedence & Logic**: All intra-zone dependencies (`SCAF` $\rightarrow$ `SHOR` $\rightarrow$ `REBAR` $\rightarrow$ `POUR` $\rightarrow$ `STRK` $\rightarrow$ `SCST` $\rightarrow$ `INSP`), vertical inter-level zone integrity constraints (`L(n)` complete before `L(n+1)` start, TWP-09 cl. 7.2), and cross-zone predecessor links are strictly satisfied.
* **Concrete Striking & Reshoring**:
  * **Mix M40-PUMP** (Bands A–D): Falsework struck at **7 days** post-pour.
  * **Mix M50-HE** (Bands E–G): Falsework struck at **4 days** post-pour.
  * **Reshoring**: `RS-16` shores installed immediately upon falsework strike on an $8.0\text{ ft} \times 8.0\text{ ft}$ grid ($\lceil \text{area} / 64.0 \rceil$ posts) and retained until the slab reaches certified 28-day full-strength age ($POUR.finish + 28$ days).

#### 2. Site-Wide Resource Utilization & Limits
All site-wide shared resources are verified with zero violations across every day of the 196-day timeline:
* **Tower Crane Shifts**: Peak daily crane demand is **9.48 hours/day** (limit: 10.0 hours/day, TWP-09 cl. 8.1).
* **Workforce Gaps / Crews**: Peak concurrent active gangs is **5 crews** (limit: 8 gangs, TWP-09 cl. 8.2).
* **Yard Soffit Shoring Stock**: Peak shoring utilization is **3,577.70 sq ft** (limit: 3,600.0 sq ft, TWP-09 cl. 8.3), accounting for 100% falsework area and 25% reshore area.
* **Yard Perimeter Scaffold Face**: Peak scaffold standing is **105.0 linear ft** (limit: 120.0 ft, TWP-09 cl. 8.3).
* **Staged Laydown Storage**: Peak laydown staging is **13 units** (limit: 16 units, TWP-09 cl. 8.4).
* **Egress Stair Cores**: At most **1 stair core zone** (`Z-A-N`, `Z-B-S`, or `Z-E-S`) is shored concurrently on any single day (limit: 1, TWP-09 cl. 7.3 and 29 CFR 1926.34).

#### 3. Temporary Works & Structural Sizing
* **Falsework Shoring**:
  * Single-post shores `SP-16` (extension 10.0–16.0 ft, rated capacity 6,000 lb) provide required 13.83 ft clear extension.
  * Design pressures:
    * L2 Bands A–C (occupied ground floor): $312.6\text{ (slab)} + 10.0\text{ (forms)} + 50.0\text{ (pump LL)} + 15.0\text{ (protective deck)} = 387.6\text{ psf}$; post spacing 3.5 ft $\rightarrow$ load/post = 4,748.1 lb ($\le 6,000\text{ lb}$).
    * L2 Band D and L3/L4 Bands A–D (pumped): $372.6\text{ psf}$; post spacing 4.0 ft $\rightarrow$ load/post = 5,961.6 lb ($\le 6,000\text{ lb}$).
    * Bands E–G (crane/bucket placement): $397.6\text{ psf}$ ($75.0\text{ psf LL}$); post spacing 3.5 ft $\rightarrow$ load/post = 4,870.6 lb ($\le 6,000\text{ lb}$).
* **Perimeter Scaffolding**:
  * Standard frame systems `SF-3` (3.0 ft base width) and `SF-5` (5.0 ft base width) bearing on continuous timber mudsills. Ground bearing pressure is 1,200 psf (allowable: 2,000 psf).
  * Duty classifications: Light (750 lb/bay, 2 planks) for Bands A–D on L3/L4; Medium (1,000 lb/bay, 3 planks) for L2 Bands A–C over occupied ground floor; Heavy (1,750 lb/bay, 5 planks on `SF-5`) for crane-placed Bands E–G.
  * Tipping restraint ties (`TIE-1`) anchored at horizontal frame junctions (13.0 ft and 32.5 ft for `SF-3`; 19.5 ft and 45.5 ft for `SF-5`) complying with 4:1 height-to-base ratio rules.
* **Lateral Frame Stability**:
  * Design lateral demand is governed by the 2% notional vertical gravity load (up to 9,511.7 lb), dominating over the 12.0 psf construction wind demand.
  * Resisted by `XB-1` diagonal cross bracing (4,000 lb/brace) across 2 to 3 braced bays per zone-lift, ensuring a 100% pass rate.
* **Crane Siting & Power Line Clearance**:
  * Operating from position `CP-C` at $(98.0, 118.0)$ covers all zone centroids within a 113.8 ft radius.
  * The governing heaviest lift (13,674 lb in Band D at 78.6 ft radius) is safely within the crane's 16,114 lb rated capacity (18% lifting margin).
  * North boundary uninsulated 34.5 kV power line (155.0 ft distance) is protected under 29 CFR 1926.1408 Option (3) with Table A minimum clearance of 10.0 ft. Boom radius is physically demarcated and restricted to 140.0 ft, maintaining a 15.0 ft buffer.

#### 4. Constraint Register & Document Hierarchy
* Register includes 69 citations across TWP-09 Rev C, 29 CFR 1926.451, 29 CFR 1926.703, 29 CFR 1926.250, 29 CFR 1926.34, and 29 CFR 1926.1408, capturing all governing thresholds, units, and bound elements.
* Superseded documents (TWP-09 Rev B) and out-of-scope facade works (MS-14) are formally excluded in accordance with project instructions.
* Dataset attribution under CC BY 4.0 is fully documented.
Deliverables:
- /filesystem/field_eng__constructability_4d__blind/output/submission.zip: zip: 6 members
- /filesystem/field_eng__constructability_4d__blind/output: 7 files