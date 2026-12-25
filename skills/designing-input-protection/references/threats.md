# Writing the threat table

A threat row is what the test equipment does to the port. Without one, no protection value
can be checked. Write each from the standard in hand; a level from memory is a placeholder.

| Field | Why it matters |
|---|---|
| Standard, edition, clause, level | Levels and waveforms change between editions and by platform |
| Open-circuit voltage (Voc) | Drives the clamp current with the source impedance |
| Source impedance (Zs) | 2 ohm line-line and 12 ohm line-earth combination wave are common; long vehicle surges are often well under 1 ohm. It decides whether a TVS can absorb the pulse |
| Waveform | 1.2/50 V and 8/20 A (combination wave), 10/1000, rectangular or decaying surge of tens of ms, ESD (sub-ns rise) |
| Coupling | Line-line, line-earth, through which network; some networks add series capacitance |
| Polarity and count | Both polarities, pulses per polarity, repetition |
| Pass criterion | A (no change), B (self-recovers), C (operator reset). Sets whether a fuse may open |

## Ask, do not assume
- Which product or platform standard governs and which edition. Generic standards (for example
  the IEC 61000-6 series) set different levels from product standards.
- Whether the customer tailors the standard (military programmes often do).
- The line's continuous maximum including regulation, not the nominal.
- Whether reverse connection must draw no current (some vehicle standards say so; then a fuse
  that opens or a unidirectional TVS ahead of the blocker fails).

## Generator models
For a first sizing, a Thevenin source (Voc, Zs) into a linear clamp is enough; that is what
`protection_check.py` does. It is optimistic about the clamp above its rated current and
ignores wiring inductance and bulk capacitance. When margin is under about 20 %, or when a
capacitor shares the pulse, simulate with a generator model that reproduces both the
open-circuit voltage and short-circuit current waveforms of the standard, and validate it on
both before trusting it (verifying-by-analysis).

## Long surges
A surge of tens of ms from a fraction of an ohm carries joules to tens of joules. A TVS that
would clamp it must dissipate (Voc - Vc)/Zs x Vc for the whole duration: usually far beyond
any package. Use a TVS with a breakdown above the surge so it ignores it, and clamp the surge
with an active stage whose FET SOA at that pulse width and case temperature is checked.
