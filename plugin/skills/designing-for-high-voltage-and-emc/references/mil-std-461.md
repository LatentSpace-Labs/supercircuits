# Scoping a MIL-STD-461 programme

- **Which tests apply** depends on the version (461G or later) and the platform and service
  (applicability table in the standard). Common for power-lead equipment: CE102, CS101, CS114,
  CS116, RE102, RS103; CE101 and RE101 for some platforms. Record which apply in the spec with
  the table reference.
- **Limits** come from the figure and curve for the platform and the power type. Use a
  controlled copy; a vendor summary is a placeholder.
- **Power quality and transients** are in other standards (for example MIL-STD-1275 for ground
  vehicles, MIL-STD-704 for aircraft); they set input protection and filter voltage ratings.
- **Setup matters**: LISNs (power-lead impedance), ground plane, cable lengths and bonding are
  defined by the standard; filter damping must hold with that setup.
- **The board owns**: input filter and protection, switching frequencies and edge rates,
  common-mode paths to chassis, shielding and connector bonding, immunity of sensitive circuits
  (CS114/CS116 injected currents, RS103 fields).
- **Plan**: pre-scan each conducted test on the bench; radiated pre-scan in a chamber or with
  near-field correlation; then formal test.
