# Thermal analysis

For a box, a baseplate or a heatsink decision use designing-heat-paths and `thermal_check.py`. This page is the short form.

1. **Power per part** at worst case (average and pulse) from the power tree and the analyses.
2. **First pass**: Tj = Ta_max + P x theta_JA. Theta-JA in datasheets is measured on a JEDEC
   test board and is often optimistic or pessimistic for your board; treat it as a first
   estimate, not a pass.
3. **Pulsed loads**: use the transient thermal impedance curve Zth(t) at the pulse width and
   duty, not the steady-state value.
4. **Board-level heat path**: copper area, plane connection, thermal via arrays under
   exposed pads, heat sinks or enclosure contact. Where margin to the policy's Tj limit is
   under about 15-20 C, run a thermal simulation or plan an early thermal measurement.
5. **Traces and planes carrying current**: size with IPC-2152 charts or a calculator based
   on it (temperature rise versus current, copper weight, plane proximity). IPC-2152
   supersedes the older IPC-2221 charts for this purpose.
6. **Measurement plan**: thermocouple or IR camera points and the condition (ambient,
   enclosure, airflow) go in the test plan, with the predicted temperatures.
