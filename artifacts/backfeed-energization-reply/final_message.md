### Summary of Deliverables & Determinations

#### 1. Formal Reply Letter
- **File Delivered**: `/filesystem/Halbray_Backfeed_Reply.docx`
- **Date of Record**: Evaluated strictly from project, municipal, and utility records as of **July 14, 2025**, through the professional lens of a licensed electrical engineer (P.E.).
- **Addressee**: Imogen Strathe, Project Manager, Halbray Community Solar LP.
- **Facility & Context**: Halbray Field Solar Site 3 (`PXA-2024-0002`), 2.3 MW ac export capacity, interconnected at 13.2 kV to feeder `ALN-159` (Halston Substation) under executed agreement `ISA-Halbray-Field-Site-3`.

---

### Key Technical & Regulatory Results

#### A. Plain Determination on July 29, 2025 Energization
Alleniom Utilities **cannot confirm unconditional energization** for July 29, 2025, as of July 14, 2025. However, energization on July 29, 2025, **is fully achievable and contingently approved**, subject to the timely clearance of one governing legal barrier on record and standard contractor lockout/safety procedures.

#### B. What Stands on the Record in the Way
1. **Absence of AHJ Final Electrical Inspection Approval (Permit `EP-25-0418`)**:
   - **What It Is**: Electrical Permit `EP-25-0418` was issued on May 12, 2025, by Graham Telford, Electrical Inspector for the Kelloway Township Building Department, to Tamsworth Electrical Constructors Inc. (Lic. `#EC-11847`). The permit covers the complete 2.3 MW ac installation: four inverter skids, ac collection system, the 2,500 kVA pad-mounted step-up transformer (`T-1`), and its 13.2 kV interconnection.
   - **What It Rests On**: Kelloway Township Ordinance 2024-03, NFPA 70 (NEC 2023 edition), Alleniom DER Interconnection Standard `DIS-01 Rev 4`, Alleniom Commissioning Procedure `ENG-PRC-014 Rev 3`, and utility tariff rules. The permit carries the explicit, non-waivable statutory condition:  
     > ***"No permitted work shall be energized before final approval."***
   - **Current Status**: Substantial construction was completed on July 3, 2025. Tamsworth booked the final electrical inspection for **Thursday, July 24, 2025**. As of July 14, 2025, this inspection remains pending.
   - **What Has to Be Done, by Whom, and When**:
     - *Actions & Responsible Parties*: Tamsworth Electrical Constructors Inc. and Halbray Community Solar LP must host Inspector Graham Telford on site on **July 24, 2025**, successfully pass inspection, and secure written final electrical approval.
     - *Submission*: Halbray must deliver a certified copy of the written approval to Alleniom DER Commissioning (`der.program@alleniom.com`, Attn: S. Rennick).
     - *Deadline*: Delivered by close of business on **Friday, July 25, 2025** (and no later than **12:00 PM on Monday, July 28, 2025**) to allow Commissioning to clear item 9 on checklist `CX-HB-03` and authorize Distribution Operations to execute switching.

2. **Operational Preconditions & Generation Isolation**:
   - **What It Rests On**: Executed summary `ISA-Halbray-Field-Site-3` ("Pre-PTO backfeed" clause) and Distribution Protection Standard `DPS-07 Rev 2 §4.1`.
   - **Requirements**: Parallel export is strictly prohibited prior to formal Permission to Operate (PTO). Tamsworth must physically lock out all twelve string inverters via padlockable disconnects `AD-1` through `AD-4` and open branch breakers on combiner panels `ACP-1` to `ACP-4`. Enclosure dead-fronts, verified grounding (< 5.0 Ω standard, measured at 3.1 Ω), and personnel clearances must be confirmed prior to energizing `T-1` and `CSB-1`.

#### C. Items Under Separate Review (Parallel Utility Workstreams)
The letter incorporates a structured engineering review confirming that all parallel utility deliverables outside the site records are satisfied:
- **Utility RTU & SCADA Telemetry**: Accepted in writing by Marcus Deele, SCADA/EMS Engineering, on 07/02/2025 (`TCS-02 §3.6`).
- **POI Recloser Hardware & Site Acceptance**: Accepted in writing by N. Achterberg, P.E., Distribution Protection Engineering, on 07/07/2025 (items 1–7 per `DPS-07 §6.2`).
- **Recloser Settings & Protection Coordination Study**: Issued by N. Achterberg, P.E., Distribution Protection Engineering, on 06/16/2025 (`DPS-07 §5.1`).
- **Interconnection Revenue Metering**: Primary meter `RM-0002` set at the 13.2 kV POI on 07/08/2025 by Alleniom Metering Services.
- **Interconnection Queue Standing**: Application `PXA-2024-0002` is active and in good standing under weekly queue reporting managed by Meera Vellanki (Interconnection Studies).
- **System Impact Study (SIS)**: Fully executed and incorporated into the ISA with no outstanding feeder upgrade requirements on `ALN-159`.
- **Backfeed Switching Order**: In active preparation by Distribution Operations (Halston Control Center) under its own switching order for execution on 07/29/2025 upon AHJ release.

#### D. Licensed Electrical Engineer Review of Facility Records
- **T-1 & Primary Overcurrent Protection**: 2,500 kVA, 13.2 kV Grounded Wye to 800Y/462 V, $Z = 5.75\%$, primary FLA = 109.4 A, secondary FLA = 1,804 A. Protected by a 15 kV, 600 A switch (`PSW-1`) with 150E current-limiting fuses (137% FLA), compliant with NEC 450.3(A).
- **Collection Switchboard CSB-1**: 800 V, 2,500 A bus, 2,000 A main breaker, four 600 A feeder breakers (`C-1` to `C-4`), one 30 A breaker (`AUX-1`). Secondary 3-phase fault current is 31.4 kA against a 65 kA SCCR rating (207% protective margin). Arc-flash labels verified installed 07/02/2025.
- **Skid Feeders C-1 to C-4**: Two parallel runs of 3 × 1/C 350 kcmil Cu RHW-2 (620 A ampacity at 75°C), exceeding continuous requirement (415 A × 1.25 = 518.8 A). Full-load voltage drops range from 0.89% to 1.49% (under 2.0% design limit).
- **Inverters & Certified Equipment List**: Four 575 kW skids (`SK-1` to `SK-4`), each with two Nordreem `NG-XT-225` and one `NG-XT-125`. Both models verified listed on `CEL-2025-Q2` (UL 1741-SB / IEEE 1547-2018).
- **Grounding & Auxiliary Systems**: Neutral solidly bonded at `CSB-1`; 4/0 AWG GEC connected to 2 AWG perimeter ground ring; earth resistance tested at 3.1 Ω. Auxiliary panel `AUX-1` feeds 8 tracker controllers (`TC-1` to `TC-8`) powering ninety-six 48 V dc slew drives.

#### E. Subsequent Path to Permission to Operate (PTO)
Following the July 29 backfeed and completion of contractor pre-start testing:
1. Halbray submits the formal PTO Request with inverter commissioning logs.
2. Standards Engineering (Evan Solberg) performs the formal Witness Test Determination under `ENG-PRC-014 Rev 3 §4.1` (evaluating certified inverters vs. switchgear protective relays).
3. System Operations Center (Shift Supervisor Lena Kovalchuk) confirms live telemetry streaming under `TCS-02 §5` prior to Alleniom issuing written PTO.

---

#### 2. OpenProject Work Package
- **Project**: DER Program Backlog Review (Project ID: `3`)
- **Work Package ID**: `#47`
- **Subject**: `Halbray Field Solar Site 3: Pre-PTO backfeed prerequisites and AHJ clearance (PXA-2024-0002)`
- **Type**: Task (`1`)  |  **Status**: New (`1`)  |  **Priority**: High (`9`)
- **Assignee**: S. Rennick (Commissioning Coordinator, User ID: `31`)
- **Schedule**: Start Date: `2025-07-14`, Due Date: `2025-07-29`
- **Content**: Details site technical data, the 5 concrete prerequisites Halbray/contractor must settle prior to switching, and the completed status of external utility reviews (RTU, recloser, settings, metering, queue, and switching order).
Deliverables:
- /filesystem/Halbray_Backfeed_Reply.docx: docx: 52 paragraphs