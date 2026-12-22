signals: sprinkler, fire protection, k-factor, hazen-williams, friction loss, hydraulic, design area, density, standpipe, fire pump, remote area, residual pressure, hose allowance; files: .pdf, .xlsx
# Fire sprinkler hydraulics
1. Take the hazard class, design density, design area, hose allowance and duration from the project documents; a value quoted from a published standard is recorded as an assumed requirement naming that standard.
2. Heads in the remote area = design area / coverage per head; the first head's flow = density x its coverage, and never below the flow at the head's minimum pressure.
3. Head flow and pressure: Q = K x sqrt(P), in gpm and psi, or L/min and bar with the metric K.
4. Friction loss per pipe by Hazen-Williams: 4.52 Q^1.85 / (C^1.85 d^4.87) psi per ft (Q gpm, d inside diameter in inches), or 6.05e5 Q^1.85 / (C^1.85 d^4.87) bar per m (Q L/min, d mm); add fittings as equivalent length and 0.433 psi per ft of rise.
5. Work from the most remote head back to the source, balancing flows where branches join; add the hose allowance where the project says.
6. Compare the demand with the water supply curve (static, residual, flow) and state the margin; tabulate each node's flow, pressure, pipe size, C and length.
