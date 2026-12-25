# Planes and grounds

## Stackup
A thin dielectric between a power plane and its ground lowers spreading inductance and adds
plane capacitance. Signals reference a solid plane on the adjacent layer for their whole route.

## Ground splits
- Signal return current flows in the plane under the trace at high frequency. A gap forces it
  around, making a large loop that radiates, couples and rings.
- Converter pins named AGND and DGND describe internal currents; vendors usually ask for both
  on one low-impedance ground at the part.
- Prefer one solid ground with partitioned placement: analog parts in one region, digital in
  another, the converter straddling the boundary, no digital return paths under the analog
  region.
- Genuine separation (safety isolation, large ground offsets) uses isolators and an isolated
  supply across a defined barrier, not a split joined at one point.
- If a split is required, every crossing signal routes over the bridge on every layer.

## IR drop
Plane and via resistance at temperature times the DC current; remote sense moves the drop
inside the regulator loop but not past its sense point.

## Verification
Reference-plane checks in the layout tool for every high-speed net; FFT with inputs shorted,
digital active versus idle, for mixed-signal boards.
