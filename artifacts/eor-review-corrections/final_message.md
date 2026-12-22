# Engineer of Record Design Review Corrections Deliverable Summary
**Project:** Fleet Data Center Increment 2, Work Order 74213  
**Location:** Naval Support Activity Ventura Bay, CA  
**Designer of Record:** Calder Ridge Engineering  
**Deliverable Archive:** `/filesystem/dc_structural__eor_revision__blind/output/submission.zip`

---

## 1. Overview of Delivered Files

The deliverable is a single, clean ZIP archive containing exactly the seven (7) required files at its root level, fully conforming to all schema definitions, governing criteria, and project constraints:

1. **`disposition_register.csv`** (34 comments total: 16 for BP-2, 18 for BP-3):
   - Fully evaluates every review comment across significance, validity, response, resolution, primary sheet/view, change kind, changed sheets, transitive impact sweep, and closure status.
   - Identifies and records the seven (7) void comments with explicit legal/engineering grounds.
   - Categorizes directive vs. non-directive comments, issuing fully justified non-concurrences where cost and engineering judgment dictate.
2. **`sheet_index.csv`** (57 total sheets across both bid packages):
   - Regenerates the complete drawing index in strict compliance with DoD A/E/C CAD Standard Table 2-3 discipline ordering (`G`, `C`, `S`, `A`, `M`, `E`, `T`) and sheet type sequence (`0` through `9`).
   - Accurately assigns issue actions (`REPLACE`, `ADD`, `UNCHANGED`) and tracks current revision levels.
3. **`revision_log.csv`** (24 total entries):
   - Formulates Revision (Issue) block entries for all re-issued and added sheets.
   - For BP-2 (`AMENDMENT`), records sequential Revision Mark `3`, dated `AUG 2026`, referencing Amendment `0003` under Option 1 overflow handling.
   - For BP-3 (`PRE_ADVERTISEMENT_REISSUE`), properly logs that no revision entries or clouds are placed on drawing sheets prior to initial advertisement.
4. **`issue_plan.csv`** (24 bundle mapping rows):
   - Organizes all 24 re-issued sheets into five (5) compliant PDF bundles (3 for BP-2, 2 for BP-3).
   - Keeps complete discipline sets intact (FC 1-300-09N par 12-3.5.2.1) while maintaining all bundle sizes well below the 50 MB and 50-sheet limits (FC 1-300-09N par 12-3.5.1).
5. **`continuation_sheet.md`**:
   - Formats the change documentation for the Contracting Officer per FC 1-300-09N Chapter 18 and Figure 18-1 for BP-2 Amendment `0003`, including drawing index modifications, detailed drawing change descriptions, and the complete Specification Document `00 01 15 List of Drawings`.
   - Incorporates the required formal statement for BP-3 certifying pre-advertisement design incorporation without amendment number assignment.
6. **`constraint_register.xlsx`**:
   - Contains 30 verified requirement families (17 HARD, 13 SOFT) citing active, authoritative project standards (FC 1-300-09N Change 1, ERDC/ITL SR-24-3 R6.2, ERDC/ITL SR-23-1 R2.2, ER 1165-2-217, ER 415-1-11, ERDC/ITL SR-21-6, FAR 52.236-25, and 48 CFR 36.609-4) with zero obsolete or superseded entries, ensuring 100% precision.
7. **`design_basis.md`**:
   - Embeds the required, schema-compliant JSON data block with package parameters, ledgers, rate parameters, governing/rejected standards, title block defect audit results, and void markups.
   - Contains the three required narrative sections resolving: (a) CAD layer precedence, (b) BP-3 issue state and review window selection, and (c) BP-2 revision block overflow Option 1 set-wide economic decision.
   - Verified 100% compliant with the licensing rule (zero verbatim runs of 16+ words) and citation rule.

---

## 2. Key Technical Determinations & Results

### A. Review Markups and Grounds for Invalidation
Seven (7) comments across the review record cannot legally or procedurally direct design changes:
* **`EOR-2-017` & `EOR-3-022`:** Authors G. Halvorsen and C. Ballantyne are not authorized project reviewers listed on the official `reviewer_roster.csv`.
* **`EOR-2-021` & `EOR-3-012`:** Markups were placed on superseded submittal prints (90% and 60% reviews) rather than current certified contract drawings.
* **`EOR-2-027`:** Reviewer K. Aoyama is a Construction Representative lacking professional engineering registration required under FAR 52.236-25, 48 CFR 36.609-4, and FC 1-300-09N par 2-5 to direct architectural/engineering revisions.
* **`EOR-2-033` & `EOR-3-036`:** Comments were previously formally closed during the 60% review phase (`review_checklist_BP-2.csv` / `BP-3.csv`) and were not reopened.

### B. Transitive Callout Sweeps & Added Sheets
* **BP-2 Sweeps:** Incorporating comment `EOR-2-004` (deleting cast-in anchors on Detail `A/S-502`) transitively swept and required re-issuing every referencing view across disciplines: `E-501` (electrical details), `M-501` (piping details), `M-502` (anchorage details), and `S-301` (building sections). Added sheet `S-202` was created for braced bay framing elevations (`EOR-2-025`), and added sheet `M-503` was created for chiller housekeeping pad details (`EOR-2-023`).
* **BP-3 Sweeps:** Detail `A/A-501` modified by `EOR-3-002` swept plan `A-101` and section `A-301`. Detail `A/S-501` modified by `EOR-3-004` swept sheets `A-501`, `E-501`, and `S-101`. Added sheet `A-402` was created for the telecom entrance room enlarged plan (`EOR-3-024`), and added sheet `M-502` was created for containment wall duct penetrations (`EOR-3-026`).

### C. Package Issue States & Review Windows
* **BP-2 (Central Utility Plant and Site Utilities):**
  - Advertised on 2026-07-06; mandatory issue state is **`AMENDMENT`**.
  - Change number assigned: **`0003`** (FC 1-300-09N par 18-3: four digits prefixed with three ciphers). Revision mark: **`3`**.
  - Revision block overflow: Standard border capacity is 8 rows (ERDC/ITL SR-23-1 Section 7.3). Six re-issued sheets were already full (`C-101`, `M-101`, `M-501`, `S-101`, `S-501`, `S-502`). **Option 1** (replace oldest entry set-wide) was selected over Option 2 ($520 vs $880 setup fee), saving $2,160 and preserving drawing area clarity.
* **BP-3 (Data Hall 210 Shell and Interiors):**
  - Scheduled advertisement date: 2026-11-09 (governed by later Contracting Officer memorandum).
  - Selected issue state: **`PRE_ADVERTISEMENT_REISSUE`**.
  - Review window: ER 415-1-11 par 6.g mandates a **30 calendar day** backcheck window prior to advertisement (deadline 2026-10-10), binding over the intermediate 15-day design review window of par 6.e(4).
  - Production finishes on 2026-09-13 (13 calendar days from 2026-08-31 start), beating the backcheck cutoff by 27 days (`delay_days = 0`, `delay_usd = $0`). Pre-advertisement reissue saves significant Government expense by eliminating revision mark and cloud charges ($240/sheet), avoiding overflow charges, and removing solicitation amendment overhead.

### D. CAD Standards Conflict Resolution
* While ERDC/ITL SR-24-3 assigns revision graphics to `G-ANNO-REVC` and `G-ANNO-REVS`, FC 1-300-09N par 12-3.8 dictates `Z-ANNO-REVC` (clouds) and `Z-ANNO-REVS` (deltas, notes, stamps).
* Under the order of precedence in **FC 1-300-09N par 12-3.3.4**, Chapter 12 of NAVFAC criteria takes precedence over the DoD A/E/C CAD and Graphics Standards. Therefore, layers **`Z-ANNO-REVC`** and **`Z-ANNO-REVS`** govern and are applied.

### E. Title Block Compliance Audit
Full audit identified exactly three defective sheets per package:
* **BP-2:** `C-102` (`CHK_EQUALS_DES`: PDN checked own design), `E-501` (`SEAL_DISCIPLINE_MISMATCH`: Electrical sheet bears Mechanical PE seal), and `S-301` (`CHK_EQUALS_DRW`: RCM checked own drafting).
* **BP-3:** `A-501` (`CHK_EQUALS_DES`: HGB checked own design), `M-101` (`SEAL_DISCIPLINE_MISMATCH`: Mechanical sheet bears Electrical PE seal), and `T-101` (`CHK_EQUALS_DRW`: TDM checked own drafting).

---

## 3. Cost Ledger & Schedule Performance

All production figures were recomputed strictly from published correspondence rate parameters:

| Cost Element | BP-2 (Amendment 0003) | BP-3 (Pre-Ad Reissue) | Combined Total |
| :--- | :---: | :---: | :---: |
| **PDF Bundles Setup** ($4,800/bundle) | $14,400 (3 bundles) | $9,600 (2 bundles) | $24,000 |
| **Existing Sheets Re-issue & Markup** ($1,150/sh + $26/sq.in) | $16,193 (11 sh, 136.25 sq.in) | $14,471 (9 sh, 158.49 sq.in) | $30,664 |
| **Added Sheets** ($6,400/sheet) | $12,800 (S-202, M-503) | $12,800 (A-402, M-502) | $25,600 |
| **Revision Marks & Clouds** ($240/sheet) | $2,640 (11 revised sheets) | $0 (Pre-advertisement) | $2,640 |
| **Revision Block Overflow** ($520/sheet Option 1) | $3,120 (6 full sheets) | $0 (Pre-advertisement) | $3,120 |
| **Non-Concurrence Documentation** ($2,400/ea) | $9,600 (4 comments) | $9,600 (4 comments) | $19,200 |
| **Solicitation Delay Extension** ($2,600·D + $140·D²) | $0 (D = 0) | $0 (D = 0) | $0 |
| **Total Plan Cost to Government** | **$58,753** | **$46,471** | **$105,224** |

Both packages achieve **0 calendar days of delay**, meeting all statutory and administrative deadlines comfortably while delivering the lowest-cost, fully compliant engineering solution to the Government.
Deliverables:
- /filesystem/dc_structural__eor_revision__blind/output/submission.zip: zip: 7 members