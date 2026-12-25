# Sensor hub rev A - architecture (agreed 2026-12-19)

- Input: fuse, TVS, ideal-diode controller for reverse polarity, pi filter.
- 48 V -> 12 V: synchronous buck controller, external MOSFETs, about 300 kHz. Largest risk:
  efficiency and MOSFET temperature in the sealed box at 70 C.
- 12 V -> 3.3 V: small integrated buck.
- MCU: a mid-range Cortex-M with internal ADC, 8 MHz crystal, supervisor.
- Output current sense: high-side shunt + current-sense amplifier into the MCU ADC.
- RS-485: isolated transceiver, termination and fail-safe bias switchable by jumper.
- 4-layer board, 1.6 mm, IPC class 2. EDA: KiCad.
- Team: Priya (lead, reviews), Ravi (layout), Sam (firmware, bring-up).
