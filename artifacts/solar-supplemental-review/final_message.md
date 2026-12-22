### Supplemental Review Memo of Record Summary

**Deliverable File:** `/filesystem/Bramwick_Commons_Screen_Memo.docx`  
**Application / Project:** Bramwick Commons Solar (1.80 MW AC Solar PV)  
**Applicant:** Bramwick Commons Solar LLC  
**Point of Interconnection (POI):** Feeder ALN-214, 12.47 kV (Larkspur Ridge Substation)  
**Governing Technical Procedure:** Standards Engineering Supplemental Review Procedure `SRP-3` (Rev 3, effective 02/10/2025)  
**Controlling Executive Directives:** Distribution Operations Backlog Review Directive `DIR-2025-0627` (06/27/2025) and Regulatory Affairs Program Tasking Memorandum (07/01/2025, §3.9 *Supplemental-Review Reversals*)  
**Accounting Record Standing Date:** July 14, 2025  
**Document Identifier:** Doc No. `IS-BRAM-2025-07-14` (Rev v2 Final)  
**Superseded Document:** Doc No. `IS-BRAM-2025-06-25` (Rev v1, dated 06/25/2025)  

---

### Key Findings and Root-Cause Audit of Prior Rev v1

Interconnection Studies conducted an audit of the countersigned memorandum `IS-BRAM-2025-06-25 Rev v1` against the Alleniom AMI Interval Load database (`Studies/ALN-214_AMI_Interval_Load_Export.xlsx`) and the DER Program records as of 07/14/2025. The audit revealed four fatal deficiencies in Rev v1:

1. **Violation of Daytime Solar Window (SRP-3 Rev 3 §4):** Rev v1 reported a feeder minimum load of 1.1 MW, resulting in an erroneous failure (1.8 MW > 1.1 MW). Technical audit reveals that 1,100 kW was the **absolute annual overnight minimum** recorded on March 23, 2025 at 03:45:00 AM in total darkness. `SRP-3 Rev 3 §4` explicitly dictates:
   > *"For solar DER, the minimum load used in this screen shall be the minimum load within the daytime window 10:00–16:00, determined from feeder AMI interval data. The absolute overnight minimum shall NOT be used. Requested DER capacity must be ≤ this daytime-window minimum for the site to pass the screen."*
2. **Erroneous Interval Cadence:** Rev v1 stated the aggregation cadence as "Sixty (60) minutes", whereas the source AMI data is native 15-minute intervals, and SRP-3 §4 mandates 15-minute interval aggregation.
3. **Inaccurate Data Window:** Rev v1 misstated the data window as `06/24/2024 – 06/24/2025`, whereas the authoritative export covers the complete 12 calendar months from `07/01/2024 00:00:00` to `06/30/2025 23:45:00` (365 days × 96 intervals/day = **35,040 intervals**; 0 missing intervals).
4. **Unjustified Study Referral:** Understating minimum load caused the application to be improperly routed toward a System Impact Study Agreement ($10,000+ study deposit and 60+ business days delay), in violation of tariff fast-track principles.

---

### Ordered Supplemental Review Screen Determinations (SRP-3 Rev 3 §3 & §4)

Each screen was re-evaluated against verified DER Program records and engineering standards as of July 14, 2025:

| Screen Identifier & Rule | Controlling Standard & Basis Relied On | Evaluated Values on Feeder ALN-214 | Determination / Call |
| :--- | :--- | :--- | :---: |
| **Screen A: Aggregate DER Penetration** | `SRP-3 §3 Screen A` / `DIS-01 Rev 4`. Total aggregate DER (existing + queued + proposed) must not exceed published feeder capacity on Hosting Capacity Map (`HCM-2024-Q2`). | Existing connected DER = **0.00 MW**; active/on-hold queued DER = **0.00 MW**; Bramwick Commons = **1.80 MW**. Feeder published capacity = **4.90 MW** (Pure Generation category). Aggregate penetration = **36.73%** (remaining unallocated capacity = **3.10 MW**). | **PASSED** |
| **Screen B: Voltage Regulation & Flicker** | `SRP-3 §3 Screen B` / `DIS-01 Rev 4`. Feeder planning study within 24 months; steady-state voltage within ANSI C84.1 Range A (±5%); voltage rise $\Delta V \le 2.50\%$; IEEE 1453 flicker compliance. | Feeder planning study completed 12/2023 (19 months elapsed, within 24-month validity window) modeled 4.90 MW export at 12.47 kV. At 1.80 MW export, calculated steady-state voltage rise $\Delta V = 1.80\% \le 2.50\%$. Range A preserved. | **PASSED** |
| **Screen C: Short-Circuit Contribution** | `SRP-3 §3 Screen C` / `DPS-07 Rev 2`. Fault duty $\le 87.5\%$ of breaker interrupting rating; feeder protection coordination margins preserved. | UL 1741-SB certified inverters limit fault contribution to 1.1–1.2 pu (<100 A primary, clears <2 cycles). Larkspur Ridge breaker 214-B rated 25.0 kA; available utility fault current 8.2 kA; total duty ~8.3 kA (**33.2%** of rating $\le 87.5\%$). Coordination margins preserved. | **PASSED** |
| **Screen D: 100% Minimum Load (Solar)** | `SRP-3 Rev 3 §4`. Requested solar capacity must be $\le$ minimum feeder load within daytime window (10:00–16:00 local clock time) across 12 complete calendar months of 15-minute AMI data. Absolute overnight minimum prohibited. | 35,040 intervals evaluated (07/01/2024–06/30/2025). 8,760 daytime intervals (10:00–15:45 start) / 9,125 intervals (inc. 16:00 start). Zero outage/switching exclusions. **Daytime-window minimum load = 2,400 kW (2.40 MW)** recorded 2025-02-12 11:30:00. Requested capacity = **1,800 kW (1.80 MW)**. Penetration = **75.0%** of daytime minimum (**+600 kW / +33.3% net operational load cushion**). | **PASSED**<br>*(Reversal of prior failed call)* |
| **Screen E: Substation Reverse Power** | `SRP-3 §3 Screen E`. Aggregate DER must not exceed substation transformer certified reverse-power capability, with reverse-power protective settings in place. | Larkspur Ridge Transformer T-1 (20/26/33 MVA, 69/12.47 kV) has certified **20.0 MVA reverse flow capability** and ANSI 32 directional relaying. ALN-214 is a designated Pure Generation circuit planned for 4.90 MW export. 1.80 MW is **9.0%** of transformer base rating. | **PASSED** |

---

### Facility Interconnection Scope (DIS-01 Table 5-1 / DPS-07 §4.2 / TCS-02 §3 & §5)

Passing supplemental review relieves the applicant of a full System Impact Study but enforces standard protective, metering, and telemetry requirements for **Medium-Scale DER (1 MW – 5 MW)** under **Category 3 Protective Equipment**:
1. **Customer Visible-Break AC Disconnect Switch:** Gang-operated, lockable, visible-break switch adjacent to POI, accessible to Alleniom personnel 24/7/365.
2. **Dedicated DER Protection Scheme:** Digital multi-function relay implementing IEEE 1547-2018 functions (ANSI 50/51, 50N/51N, 27/59, 81U/81O, anti-islanding).
3. **Utility-Owned POI Recloser:** Pad-mount or pole-mount recloser with SEL-651R control cabinet implementing ANSI 50/51, 50N/51N, 27/59, 81U/81O, 25 (synch-check), 32 (directional power), and 79 (auto-reclose blocking from customer side).
4. **SCADA Telemetry & Utility RTU:** Utility-owned RTU providing real-time telemetry to the System Operations Center (MW, MVAR, 3-phase kV, Hz, breaker status, alarms). Under `TCS-02 §5`, verified live SCADA telemetry is a mandatory condition precedent for Permission to Operate (PTO).
5. **Bidirectional Revenue Metering:** Primary-metered solid-state revenue metering with interval data recording (IDR).
6. **Inverter Grid Support:** Certified inverters per `CEL-2025-Q2` (UL 1741-SB, IEEE 1547-2018 Category B reactive volt-var/volt-watt curves, Category III abnormal disturbance ride-through).

---

### Official Disposition and Operational Actions

1. **Official Disposition Call (`SRP-3 Rev 3 §6(d)`):**  
   **ADVANCE WITHOUT STUDY AGREEMENT.**  
   The application passes all ordered supplemental review screens. The preliminary requirement for a System Impact Study Agreement is cancelled.
2. **Interconnection Queue Action:**  
   Release screening hold on Bramwick Commons Solar in the ICQ master register and update project status to **"ISA Drafting"**.
3. **Formal Supersession (`SRP-3 Rev 3 §6(f)`):**  
   Memorandum `IS-BRAM-2025-06-25 Rev v1` is formally **SUPERSEDED AND VOIDED**. An administrative cross-reference notice linking to `IS-BRAM-2025-07-14 Rev v2` has been affixed to the cover of the superseded record.
4. **Agreement Execution:**  
   Authorize the DER Contracts group to issue the standard Interconnection Service Agreement (ISA) package within ten (10) business days, incorporating the Category 3 protective and telemetry scope.
5. **Regulatory & Backlog Reporting:**  
   Report this file closure as an executed *Supplemental-Review Reversal* pursuant to §3.9 of the Regulatory Affairs Tasking Memorandum for executive reporting to Director Harriet Ngoyi and VP Dana Whitcomb.

---

### Verification and Deliverable Details

The deliverable `/filesystem/Bramwick_Commons_Screen_Memo.docx` was authored and validated using `python-docx`, incorporating:
* Professional corporate letterhead, document control metadata table, and executive callout blocks.
* Explicit section headers with `keep_with_next` formatting, repeat table headers (`tblHeader`), row-split protection (`cantSplit`), and cell padding.
* Exact mathematical data census (35,040 total intervals, 8,760 daytime intervals, 2,400 kW daytime minimum on 2025-02-12 11:30:00, 1,100 kW overnight minimum on 2025-03-23 03:45:00, zero exclusions).
* Full engineering signature blocks for Reviewing Engineer Priya Ranganathan and Manager Meera Vellanki (dated 07/14/2025), along with executive regulatory concurrence citations.
Deliverables:
- /filesystem/Bramwick_Commons_Screen_Memo.docx: docx: 171 paragraphs