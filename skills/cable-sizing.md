signals: cable, conductor, feeder, ampacity, voltage drop, breaker, conduit, derating, panel, short circuit, branch circuit, overcurrent; files: .pdf, .xlsx
# Cable and feeder sizing
1. For each circuit take the load (kW or kVA, power factor, phases, voltage) and the route length from the documents; note continuous loads.
2. Design current: 1000 x kVA / (sqrt(3) x V) for three-phase, V in volts; apply 125% for continuous loads where the code requires it.
3. Ampacity from the table the project cites, at the insulation temperature rating allowed by the terminations; apply ambient and grouping correction factors. With no table in the project, use a published table and record the value as an assumed requirement naming that table.
4. Voltage drop: 3-phase VD = sqrt(3) x I x L x (R cos phi + X sin phi), per conductor length, against the stated limits for feeder, branch and total.
5. Choose the smallest listed size that meets both ampacity and voltage drop; say which governs. Use parallel sets when one conductor exceeds the largest practical size.
6. Overcurrent device at or below the conductor ampacity per the stated rule; check conduit fill (one conductor 53%, two 31%, more 40%).
7. Tabulate per circuit: load, current, size, ampacity after factors, VD %, device, conduit, governing criterion and source table.
