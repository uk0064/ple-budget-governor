signals: cooling load, sensible, latent, airflow, cfm, chilled water, gpm, delta t, supply air, crac, crah, heat gain, tons, redundancy, hvac; files: .pdf, .xlsx
# Cooling load and airflow
1. List each heat source the documents give with its basis: equipment or IT kW, lighting and plug density, people, envelope, and any diversity or growth factor they state.
2. Sum sensible and latent loads separately; 1 kW = 3,412 Btu/h, and 1 ton = 12,000 Btu/h = 3.517 kW.
3. Supply airflow from the sensible load: CFM = Btu/h / (1.08 x delta T in F), or m3/s = kW / (1.21 x delta T in K), with the supply and return temperatures the project states; correct the air factor for altitude when the site is high.
4. Chilled-water flow: GPM = Btu/h / (500 x delta T in F), or L/s = kW / (4.19 x delta T in K), at the design supply and return water temperatures; adjust the factor for glycol.
5. Size units against the stated redundancy (N+1, 2N): with the largest unit out, the rest must still carry the load.
6. Tabulate per space or unit: load, delta T, airflow, water flow, unit count and redundancy, and the source of each input; say which input governs.
