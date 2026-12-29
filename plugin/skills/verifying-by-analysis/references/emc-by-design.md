# EMC by design and pre-compliance

## Design rules that prevent most problems
- Know the standard and class early (from the spec); limits drive filter and layout choices.
- Smallest possible loop area for every high di/dt path (switching converters, gate drives,
  pulsed loads); smallest possible area for high dv/dt nodes (switch nodes).
- Solid reference plane under fast signals; no slots in the return path; stitch planes and
  pour edges.
- Cables are the main antennas: filter and protect every signal and power line at the
  connector, bond shields to chassis at the entry, keep fast circuits away from connectors.
- Slow edges where timing allows (series resistors, drive strength); spread-spectrum clocks
  where the system tolerates them.
- ESD and surge protection at the point of entry, with a short path to the return.

## Pre-compliance (relative, not a pass)
- Conducted emissions with a LISN and a spectrum analyser; radiated sniffing with near-field
  probes; common-mode current on cables with a current probe.
- Record a full baseline (mode, firmware, load, cable layout, distances, analyser settings,
  ambient spectrum) and repeat it before and after each change.
- Symptoms and their usual causes:
  - peaks that track converter frequency or load: the converter (loop area, input filter)
  - spectrum changes with cable routing: common-mode current on the cable
  - fails only when two subsystems run together: shared return impedance
  - narrow peaks only in the enclosure: seams or apertures
- Pre-compliance results show direction of change. Only accredited testing shows compliance.
