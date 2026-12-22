### Executive Summary & Transmittal

Standards Engineering and the System Operations Center (SOC) have been issued the formal witness-test scope, scheduling package, and operational release determinations for the municipal commissioning checklist batch as the administrative, technical, and regulatory record stands on **July 14, 2025** (prior to the August 15, 2025 Alleron Municipal League response deadline and the September 10, 2025 APUC briefing).

The deliverables have been completed, verified, and filed at:
1. **Primary Working Deliverable**: `/filesystem/Municipal_Witness_Test_Package.docx`
2. **Program Office Document Store**: `/DER_Program/Commissioning/Municipal/Municipal_Witness_Test_Package.docx` (filed and verified via Nextcloud WebDAV/file storage)
3. **OpenProject Case Tracking**: Work Package **#45** updated with full batch determination and closed; child scheduling tasks **#47** and **#48** logged, assigned to Lead Standards Engineer Evan Solberg, and linked to Case #45.

---

### 1. Municipal Batch Scope Determination (As of 07/14/2025)

The batch was established by reviewing the six municipal commissioning checklists (`Checklist_Cravenwood_High.pdf` through `Checklist_Tresbay_Community_Center.pdf`) against the DER Program’s administrative records, OpenProject case tracking (Project 3, Work Package #45), and the Commissioning Wiki:

* **In-Scope Municipal Arrays (5 Arrays)**:
  1. **Cravenwood High School Array** (860 kW AC, `COMM-CK-CRV-HS-01`, Application PXA-2024-0779, Feeder ALN-137)
  2. **Darnwick Elementary School Array** (640 kW AC, `COMM-CHK-DARN-ELEM`, Secondary Service POI)
  3. **Holcott Public Library Array** (510 kW AC, `CX-HOL-LIB-01`, Transformer T-4 Secondary POI)
  4. **Lockmere Middle School Array** (720 kW AC, `COMM-LKM-MS-2025-06`, Application PXA-2024-0793, Feeder ALN-152)
  5. **Marden Falls Water Reclamation Facility (WRF) Array** (980 kW AC, `DER-CX-2025-0624-MFWRF`, MV Interconnect POI)

* **Out-of-Scope Determination (1 Array)**:
  * **Tresbay Community Center Array** (560 kW AC, `COMM-2025-TRB-01`, PXA-2025-0061): Formally **WITHDRAWN** on **07/09/2025** per Town of Tresbay notice and OpenProject Case #45 record. It is determined **OUT OF SCOPE** for witness-testing and waiver processing.

* **Reconciliation of Other Municipal Facilities in League Correspondence**:
  * *Brookfen North High School (720 kW)* and *Brookfen West Elementary (640 kW)* are construction-complete sites awaiting scarce utility RTUs and reclosers governed under the OG-17 equipment allocation queue (OpenProject Case #41); no commissioning checklists were submitted.
  * *City of Elmsworth Municipal Service Center (900 kW)* is parked at intake screening awaiting queue/re-filing resolution between PXA-2023-0412 and PXA-2025-0198 (OpenProject Case #38). Neither Brookfen nor Elmsworth is part of this commissioning checklist batch.

---

### 2. Equipment Carriage & Witness-Test Waiver Eligibility Audit

Under the governing **Witness Test and Waiver Procedure (ENG-PRC-014 Rev 3 §3)**, witness-test waivers apply *only* to power conversion equipment carried on the *current* edition of the Certified Equipment List (**CEL-2025-Q2**, published 04/30/2025). Listings on superseded editions (CEL-2024-Q4) do *not* confer eligibility, and delisting between editions is a substantive event reflecting non-renewal or decertification under UL 1741-SB.

| Facility / Array Name | Nameplate AC | Installed Inverter / PCS Equipment | Current CEL Status (CEL-2025-Q2) | Equipment Carriage Call | Witness-Test Obligation |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **Lockmere Middle School** | 720 kW | Torvane Electric TE-180K (4 units) | **Carried** (Inverters Tab, Row 14; UL 1741-SB, eff. 12/09/2024) | **CARRIED** | **Waiver Eligible** — On-site witness test can be waived |
| **Marden Falls WRF** | 980 kW | Solmery Power SM-245K-3P (4 units) | **Carried** (Inverters Tab, Row 7; UL 1741-SB, eff. 01/27/2025) | **CARRIED** | **Waiver Eligible** — On-site witness test can be waived |
| **Cravenwood High School** | 860 kW | Solmery Power SM-215K-3P (4 units) | **Carried** (Inverters Tab, Row 6; UL 1741-SB, eff. 11/18/2024) | **CARRIED** | **Waiver Eligible** — On-site witness test can be waived |
| **Darnwick Elementary School** | 640 kW | Arvexa PV-750 (1 central unit) | **Unlisted** (Absent from CEL-2025-Q2 and superseded CEL-2024-Q4) | **NOT CARRIED** | **MANDATORY ON-SITE WITNESS TEST REQUIRED** |
| **Holcott Public Library** | 510 kW | Selvix SV-720 (1 central unit) | **Delisted** (Listed on Q4-2024 Row 28 under UL 1741-SA, but removed from Q2-2025) | **NOT CARRIED** | **MANDATORY ON-SITE WITNESS TEST REQUIRED** |

*Note on Authority*: In strict adherence to ENG-PRC-014 Rev 3 §4.1, formal waiver execution authority is retained exclusively by Standards Engineering (Evan Solberg). The Program Office establishes technical carriage eligibility; the final waiver disposition remains with Standards Engineering.

---

### 3. Witness-Test Package for Non-Carried Arrays (Darnwick & Holcott)

In accordance with ENG-PRC-014 Rev 3 §4.2, facilities with non-carried power conversion equipment must undergo full on-site commissioning witness testing prior to Permission to Operate (PTO):

#### A. Technical Scope of Testing & Governing Basis
1. **Anti-Islanding Function Test**: Physical interruption of the utility supply under 33%, 66%, and 100% active power export. Verification of cease-to-energize trip clearing time $\le 2.0\text{ s}$ with no sustained run-on island (*Basis: IEEE 1547.1-2020 Clause 5.11; DIS-01 Rev 4 Table 5-1*).
2. **Protective Relaying & Trip Settings Verification**: Secondary injection testing across protective relay trip boundaries: Overvoltage (ANSI 59-1, 59-2), Undervoltage (ANSI 27-1, 27-2), Overfrequency (ANSI 81O-1, 81O-2), and Underfrequency (ANSI 81U-1, 81U-2) (*Basis: IEEE 1547.1-2020 Clauses 5.2/5.3; DIS-01 Rev 4 §5.1, Tables 5-1 & 5-2*).
3. **Abnormal Voltage and Frequency Ride-Through**: Functional validation that the inverter withstands momentary grid transients per IEEE 1547-2018 Category II mandatory ride-through curves (*Basis: IEEE 1547-2018 Clause 6; DIS-01 Table 5-1*).
4. **Cease-to-Energize, Reconnection Timing & Voltage Restoration Delay**: Verification of a strict 300-second (5-minute) delay following grid restoration within normal service thresholds ($0.917\text{--}1.05\text{ p.u.}$, $59.5\text{--}60.5\text{ Hz}$) before re-synchronization (*Basis: IEEE 1547-2018 Clause 4.10; DIS-01 §5.2*).
5. **Phase Rotation, Synchronism & Voltage Unbalance**: Verification of phase sequence alignment and voltage unbalance trip protection ($\le 3\%$) (*Basis: IEEE 1547.1 Clause 5.4; DPS-07 Rev 2 §6.2*).
6. **Reactive Power & Voltage Regulation (Volt-VAR / Volt-Watt)**: Verification of autonomous reactive power absorption/injection along the standard DIS-01 Volt-VAR default characteristic curve (*Basis: IEEE 1547-2018 Clause 5; DIS-01 §6.2*).
7. **Visible-Break Lockable Utility Disconnect Verification**: Physical inspection, open-circuit, and padlock lockout-tagout (LOTO) verification under load/no-load (*Basis: DIS-01 Table 5-1; National Electrical Code Articles 690/705*).

#### B. Roles & Responsibilities
* **Test Performer**: The municipal host customer and its designated EPC/commissioning contractor must provide qualified operating personnel, the site-specific switching plan, and calibrated test equipment.
* **Test Witness**: A qualified Alleniom Commissioning Engineer from Standards Engineering (or designated utility witness engineer) who formally audits, records, and dispositions the test run on-site.

#### C. Mandatory Prerequisites (What Must Be on File First)
Pursuant to ENG-PRC-014 Rev 3 §4.3, the on-site witness test will *not* be scheduled until the following documentation is uploaded, reviewed, and approved:
1. Approved site-specific Commissioning Test Plan conforming to IEEE 1547.1.
2. Passed construction-complete walkdown inspection (Sections 1–4 of the Commissioning Checklist).
3. Final P.E.-stamped as-built electrical single-line diagram (SLD) and AC/DC schematics.
4. Approved protection coordination settings sheet matching DIS-01 Rev 4 clearing times.
5. NIST-traceable calibration certificates for all secondary injection test sets and power quality analyzers dated within 12 months.
6. Manufacturer non-certified technical dossier (factory type-test reports, third-party laboratory test data).
7. Documented NFPA 70E electrical safety protocol and site arc-flash hazard analysis.

---

### 4. System Operations Center (SOC) Release Determinations

Under **Telemetry and Communications Standard TCS-02 Rev 1 §5**, all DER facilities rated $\ge 500\text{ kW}$ require utility-owned RTU and live SCADA telemetry confirmed by the SOC prior to PTO. As confirmed in the SOC PTO-Hold Log (`DER-EQP-SOC-PTOH`), this is an absolute standard with no provisional or conditional exceptions.

| Facility Name | Capacity | Carriage Call | Telemetry / RTU Standing (TCS-02 §5) | SOC Release Recommendation |
| :--- | :---: | :---: | :--- | :--- |
| **Lockmere Middle School** | 720 kW | **CARRIED** | **PASS** — RTU-LKM-171-04 installed 06/12/2025; SCADA verified end-to-end under TKT-25-04188; live continuous points at SOC since 06/17/2025 15:20. | **CAN BE ASKED TO RELEASE**<br>*(Pending Standards Engineering waiver signature)* |
| **Marden Falls WRF** | 980 kW | **CARRIED** | **PASS** — Utility RTU installed, provisioned, and verified with SOC via DNP3.0 over cellular; continuous analog/status telemetry active. | **CAN BE ASKED TO RELEASE**<br>*(Pending Standards Engineering waiver signature)* |
| **Cravenwood High School** | 860 kW | **CARRIED** | **PENDING** — Equipment is waiver-eligible, but Section 5.5 of checklist explicitly records: "PTO withheld until live telemetry confirmed by SOC." RTU delivery queued. | **CANNOT BE RELEASED**<br>*(Held on TCS-02 §5 telemetry condition)* |
| **Darnwick Elementary School** | 640 kW | **NOT CARRIED** | **PENDING** — RTU allocation unscheduled; Section 5.5 incomplete. | **CANNOT BE RELEASED**<br>*(Dual hold: uncertified inverter + telemetry)* |
| **Holcott Public Library** | 510 kW | **NOT CARRIED** | **PENDING** — RTU allocation pending; Section 5.5 incomplete. | **CANNOT BE RELEASED**<br>*(Dual hold: delisted inverter + telemetry)* |

**SOC Release Summary**: Exactly **two (2) arrays**—**Lockmere Middle School** and **Marden Falls WRF**—satisfy both technical prerequisites (CEL carriage for waiver eligibility and live confirmed telemetry) and can be immediately transmitted to the SOC for PTO release upon execution of the waiver certificate by Standards Engineering.

---

### 5. Case Tracking Reconciliation & Case Closure

In accordance with DER Program Office governance, OpenProject Case **#45** (`Process the municipal witness-test waiver batch`) has been reconciled against the package determinations:
1. **Logged Scheduling Item (WP #47)**: `Schedule on-site witness test — Darnwick Elementary School Array` (Project 3, Type: Task, Priority: High, Assignee: Evan Solberg, Due: 2025-08-15).
2. **Logged Scheduling Item (WP #48)**: `Schedule on-site witness test — Holcott Public Library Array` (Project 3, Type: Task, Priority: High, Assignee: Evan Solberg, Due: 2025-08-15).
3. **Traceability Links**: Formal relations (`includes`) created connecting parent Case #45 to child tasks #47 and #48.
4. **Batch Determination Recorded**: A comprehensive engineering determination memorandum was logged as an official comment on Work Package #45 (Activity #61).
5. **Case Closure**: Because the arrays named in the package (Darnwick and Holcott for witness testing; Lockmere and Marden Falls for SOC release; Cravenwood for telemetry hold; Tresbay withdrawn) and the scheduling items standing on Case #45 agree in all particulars, Case #45 has been updated to **Closed** (`status_id: 12`, `done_ratio: 100`).

The comprehensive formal package is fully rendered and accessible in the Word deliverable `Municipal_Witness_Test_Package.docx`.
Deliverables:
- /filesystem/Municipal_Witness_Test_Package.docx: docx: 213 paragraphs