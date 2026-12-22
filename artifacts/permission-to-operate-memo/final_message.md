### Executive Summary of Deliverables & Key Results

#### 1. Primary Deliverable: Engineering Memorandum
- **File Path**: `/filesystem/Corwyn_PTO_Memo.docx`
- **Format**: Microsoft Word Document (.docx), 12 pages, 3,808 words, fully formatted with standard 1-inch margins, executive callout box, metadata header, four comprehensive data/audit matrices with XML-enforced repeated header rows (`tblHeader`) and row-split prevention (`cantSplit`), running headers and footers with dynamic page numbering (`Page X of 12`), and a formal Professional Engineer certification seal block.
- **Addressee**: Lena Kovalchuk, Shift Supervisor, System Operations Center (SOC)
- **Signatory**: Reviewing Engineer, P.E., DER Program Office, State of Alleron Professional Engineer License `#PE-04182`
- **Record Baseline Date**: July 14, 2025
- **Requested Commercial Energization Date**: August 4, 2025 (requested by Nadia Ferreira-Holt, Director of Property Operations, Corwyn Realty Partners, on July 10, 2025)

#### 2. OpenProject Deliverable: Tracking Work Package
- **Project**: `DER Program Backlog Review` (Project ID: `3`, identifier: `der-backlog-review`)
- **Work Package ID**: `#47`
- **Subject**: `Permission to Operate determination: Corwyn Office Complex PV (PXA-2023-0629)`
- **Assignee**: Lena Kovalchuk (User ID: `13`)
- **Status / Priority**: `New` / `Normal` (Type: `Task`)
- **Timeline**: Start Date: `2025-07-14`, Due Date: `2025-08-04`
- **Content**: Detailed determination, 8-point audit evidence baseline, explicit carve-out of the four separate-review matters, confirmation of zero record impediments, and the complete pre-PTO operational cutover checklist for SOC, Corwyn Realty Partners, Brantley Electric Company, and the DER Program Office.

---

### Core Engineering & Regulatory Determination

**Permission to Operate (PTO) CAN ISSUE on August 4, 2025.**

A comprehensive audit of the complete engineering, commissioning, contractual, municipal, and testing record as it stands on **July 14, 2025**, demonstrates that **nothing on the record stands in the way of issuing Permission to Operate**. Every statutory condition precedent under Alleniom Utilities Interconnection Tariff Section 12, the Interconnection Service Agreement (ISA), Alleniom Distribution Interconnection Standard DIS-01 Rev 4, Telemetry & Communications Standard TCS-02, and Distribution Protection Standard DPS-07 has been satisfied and verified in the field.

---

### Key Technical, Contractual & Testing Results (Record Baseline: 07/14/2025)

1. **Facility Architecture & Export Rating**:
   - **Site Location**: 2400 Corwyn Parkway, Wrenford, Alleron 04WR; Feeder `ALN-072` (13.2 kV three-phase radial distribution circuit out of Halston Substation).
   - **Classification**: Commercial Small-Scale DER (500 kW – 1,000 kW ac, Category 2 under DIS-01 Rev 4).
   - **Generation Fleet**: Five (5) Vexlar `VX-140C` string inverters (140 kW ac, 480 V, 3-phase, 168 A FLA each) operating on firmware build `v4.2.7` across five parking canopies (Canopies C1–C5, 841.5 kW dc nameplate), aggregating to exactly **700 kW (ac)** export capacity at the Point of Interconnection (utility pole 2400-N).
   - **Collection & GSU**: Main switchboard `SWBD-PV` (480Y/277 V, 1,200 A bus, 35 kA SCCR) stepping up through a dedicated 750 kVA pad-mounted transformer `T-1` (480Y/277 V to 13.2 kV grounded wye, $Z = 5.75\%$) with a primary 15 kV, 200 A load-break disconnect switch `PSW-1`.

2. **Interconnection Agreement Status (Tariff §12.2, DIS-01 §7)**:
   - Agreement `ISA-Corwyn-Office-Complex` was executed in full on September 12, 2024, by Dana Whitcomb (VP, Distribution Operations, Alleniom) and September 10, 2024, by Nadia Ferreira-Holt (Corwyn Realty Partners).
   - Approved export capacity is 700 kW ac; as-built facility matches contractual scope with zero capacity shifts or required amendments.

3. **Authority Having Jurisdiction (AHJ) Electrical Approval (DIS-01 §6.2)**:
   - City of Wrenford Department of Inspections Electrical Permit `WEP-25-0317` (issued 05/27/2025).
   - All phased inspections passed: underground (06/03/2025), pads and ground ring (06/09/2025; grid measured at $4.2\ \Omega$, complying with DPS-07 $< 5.0\ \Omega$), canopy rough-in (06/16/2025), and equipment setting (06/23/2025).
   - **Certificate of Final Approval** issued unconditionally on **July 2, 2025**, by Dolores Achebe, Chief Electrical Inspector, authorizing utility parallel operation.

4. **Certified Equipment List (CEL) & Manufacturer Conformance (Tariff §12.3, DIS-01 §5.1)**:
   - Vexlar VX-140C is actively listed on `CEL-2025-Q2` (Row 18, Inverters tab, effective 09/16/2024).
   - Manufacturer Certificate of Conformance `VX-CC-25-0522` (dated 05/22/2025, Ingrid Marsh, QA Manager) on file, certifying compliance with UL 1741-SB (3rd Ed. Rev. 2021) and IEEE 1547-2018 (Category III abnormal / Category B normal performance) under CTL Test Report CTL-24-1187.

5. **Mandatory Witness Testing & Anti-Islanding Verification (ENG-PRC-014 Rev 3 §4.1)**:
   - Non-waivable witness test conducted **July 8, 2025** (08:10–15:35) under Distribution Operations switching order `DO-2025-0677`, observed live by Lena Kovalchuk (SOC Shift Supervisor).
   - All protective trip thresholds (OV1/OV2, UV1/UV2, OF1/OF2, UF1/UF2) passed within statutory trip limits.
   - **Anti-Islanding Test**: Facility opened under 608 kW ac load at the POI recloser. All five inverters ceased export in **0.39 to 0.46 seconds**, well under the 2.0-second mandatory ceiling in IEEE 1547-2018 and DIS-01 §8.4.
   - **Enter-Service Delay**: Inverters resumed parallel generation after 301 to 304 seconds (exceeding the 300-second minimum).
   - Witness Test Record `WT-0629-01 Rev 0` signed with an unconditional **PASS** by M. Halbrook, P.E. (AFE-1042) and S. Rennick (Commissioning Coordinator), with zero open punch-list items.

6. **Metering, Telemetry & Auxiliary UPS Validation (Tariff §12.4, TCS-02 §3.4 & §4)**:
   - Primary bidirectional revenue meter `RM-0629` set, ratio/burden tested, and verified delivering/receiving active and reactive registers on July 8, 2025.
   - Norstead `NPC-38` DNP3 RTU point-to-point and end-to-end telemetry verified and accepted on July 8, 2025, by Marcus Deele (SCADA/EMS Engineering) and confirmed active on the SOC console by Lena Kovalchuk.
   - Station service auxiliary circuit from panel `PP-1` backed by a Corvane `OL-1500R` 1.5 kVA online UPS demonstrated **5.5 hours** of continuous backup ride-through under 135 VA secondary load, exceeding the 4.0-hour requirement in TCS-02 §3.4 by 37.5%.

7. **Financial Ledger & Administrative Status (Tariff §12.5)**:
   - Construction Work Order `WO-44812` ledger balance is **$0.00** (paid in full; $68,450.00 billed and received).
   - Active Queue Report (07/14/2025) lists docket PXA-2023-0629 as `"commissioning"`.
   - Audited and confirmed **absent** from the SOC PTO Hold Log, the Abnormality Hold List, the Standards Conflict Hold List, and the Completed Sites Awaiting Equipment registry.
   - Master Commissioning Checklist `CX-CW-01 Rev 2` fully executed and closed on July 14, 2025, by Commissioning Coordinator S. Rennick.

---

### Four Matters Expressly Excluded from this Memo (Under Separate Review)

In strict accordance with program instructions, the following four matters are under separate engineering review outside these records and are excluded from the scope of this memorandum:
1. **RTU and POI Recloser Field Installation, Configuration, and Commissioning**: Maintained and reviewed under the operating jurisdiction of SCADA/EMS Engineering (Marcus Deele) and Distribution Protection Engineering.
2. **POI Recloser Settings & Protection Coordination Study**: Formulated, issued, and archived independently by Distribution Protection Engineering.
3. **Queue Position Administration**: Managed exclusively by Meera Vellanki (Interconnection Studies Manager) under weekly queue reporting.
4. **System Impact Study & Conditions**: Performed and archived by Ivo Grantham's DER Planning Group.

---

### Obstacles, Prerequisites & Cutover Action Plan

#### 1. Deficiencies on the Record
- **Findings**: **Zero (0) obstacles, deficiencies, or non-conformances** exist on the record. Neither Corwyn Realty Partners nor Alleniom Utilities has any corrective or remedial action to settle prior to commercial operation.

#### 2. Operational Cutover Roadmap for August 4, 2025
Because all substantive engineering prerequisites are 100% satisfied, the remaining activities are routine day-of-energization switching and administrative cutover tasks. All can be accomplished smoothly on or before August 4, 2025:

- **By System Operations Center (Lena Kovalchuk / SOC Shift Operator)**:
  1. *Moment-of-Issuance Telemetry Audit (`TCS-02 §5(c)`)*: On the morning of 08/04/2025 (07:00–08:30), visually verify on the EMS console that telemetry points from Norstead RTU NPC-38 (feeder ALN-072, Pole 2400-N) are online, reporting valid analog values (voltages, currents, frequency), and unflagged. (*Feasible: Yes, routine 15-minute check.*)
  2. *Formal Written PTO Issuance (`Tariff §12.2`, `ISA Art. 6.2`)*: Execute and transmit the formal Permission to Operate authorization notice to Nadia Ferreira-Holt (`nferreira@corwynrealty.com`) by 09:00 on 08/04/2025. (*Feasible: Yes, routine administrative release.*)
  3. *Distribution Switching Order Execution (`DPS-07 §6.3`)*: Issue Distribution Switching Order `DO-2025-XXXX` directing field dispatch / SCADA close of the POI recloser on feeder ALN-072 and supervise first parallel operation. (*Feasible: Yes, routine dispatch order.*)

- **By Corwyn Realty Partners (and Electrical Contractor Brantley Electric Company)**:
  1. *Operating Representative Standby (`ISA Art. 8.1`)*: Ensure designated operating representative Nadia Ferreira-Holt (Property Management Office: `612-555-0827`) and Brantley Electric qualified personnel (Lead Electrician K. Osei, Alleron License `#EC-12306`) are on site and on telephone standby during energization. (*Feasible: Yes, customer requested date and has personnel on standby.*)
  2. *Switch Alignment & Parallel Cutover (`DIS-01 §6.5`)*: Under SOC direction, close medium-voltage disconnect `PSW-1`, main breaker `SWBD-PV`, and sequentially close inverter disconnects `AD-C1` through `AD-C5`, observing the 300-second enter-service delay. (*Feasible: Yes, routine on-site switching.*)

- **By DER Program Office (Interconnection Studies / Commissioning)**:
  1. *Queue Status Update*: Update docket PXA-2023-0629 in the Active Queue Report from `"commissioning"` to `"in-service / operational"` upon confirmation of cutover. (*Feasible: Yes, immediate post-cutover action.*)
  2. *Master Dossier Archival*: Archive the complete executed dossier (ISA, AHJ final approval, CEL certificate, witness test record, commissioning checklist, and issued PTO letter) into permanent APUC corporate archives. (*Feasible: Yes, post-cutover close-out.*)
Deliverables:
- /filesystem/Corwyn_PTO_Memo.docx: docx: 201 paragraphs