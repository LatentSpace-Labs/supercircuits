# Tank gauge rev A - architecture (approved 2026-12-20)
- 60 V store sensed by a two-resistor divider into the ADC. Error = |tolerance mismatch| + |TCR mismatch| x 65 K + |drift|.
- 5 V to 3.3 V linear regulator.
- Reverse blocker in series with the input.
- Bleed resistor across the 100 uF store.
