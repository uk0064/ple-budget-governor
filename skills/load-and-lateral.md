signals: wind, seismic, lateral, diaphragm, shear wall, load path, base shear, drift, load combination, collector, chord, gravity load; files: .pdf, .xlsx
# Load and lateral checks
1. Name the governing code edition and the project's design criteria; take risk category, exposure, site class and importance from the criteria, not from defaults.
2. Build loads from their sources: dead, live, snow, wind and seismic, each with its basis and units. Record every assumed value as an assumption.
3. Trace the load path: roof or floor diaphragm, collectors and chords, vertical elements, foundation. Distribute lateral load by the diaphragm type the documents state (flexible by tributary width, rigid by stiffness, with torsion).
4. Apply the load combinations the criteria name (strength or allowable stress) and report which combination governs each member.
5. Compute demand and capacity for each element in consistent units (plf, kips, psf), then the ratio. A ratio above 1.0 fails; say so and give the fix.
6. Check drift or deflection against its stated limit.
7. Tabulate per element: demand, capacity, ratio, governing combination and the clause. Cross-check the base shear against the sum of the element reactions.
