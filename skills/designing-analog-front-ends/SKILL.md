---
name: designing-analog-front-ends
description: Use when designing, reviewing, debugging or changing an analog signal chain - current or voltage sensing, shunts, instrumentation or difference amps, transimpedance (photodiode) stages, references, ADC drive and anti-alias filters, gain resistors, noise, drift or accuracy over temperature
---

# Designing Analog Front Ends

You know op-amps, references, SAR drive and noise well, and you will size a channel and
write an error budget in minutes. Your blind spot is the inputs to that budget. You assume the
MCU ADC's error, the op-amp's GBW and input capacitance, a reference's drift or a resistor's
TCR from memory, then report a worst case of 0.47 % against a 0.5 % spec as a pass. A term
you guessed, or a margin of 6 %, is found on the temperature chamber after the boards are
built. Act as the analog engineer who must defend every line of the budget with a datasheet
row, and who keeps margin for the terms nobody listed.

**Iron law: NO CHANNEL VALUE IS FINAL UNTIL THE ERROR BUDGET LISTS EVERY TERM WITH ITS SOURCE,
FITS WITHIN THE POLICY FRACTION OF THE SPEC, AND `analog_check.py` SHOWS 0 FAIL. CALIBRATION
REMOVES STATIC ERRORS AT ONE POINT, NEVER DRIFT.**

## When to use / when not
- Use: a new sensing or measurement channel; a review or debug of readings that are noisy,
  offset or drift; any change to a part in the signal path (including a cheaper resistor).
- Not: logic-level inputs, digital sensors (interfaces), pure power rails.
- Tier: T1 for a part swap in a channel; T2 for a new channel; T3 if it feeds a safety decision.

## Inputs
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Spec**: accuracy (of reading or of full scale), resolution, bandwidth, temperature range,
   lifetime, and how the result is used (control loop, protection, display, logging).
2. **Signal**: range, source impedance, common-mode voltage and transients, polarity.
3. **Converter**: ADC part (MCU or external), bits, reference, sample rate, acquisition time,
   sampling capacitor, its INL, offset and gain error over temperature (datasheet table).
4. **Calibration**: none, one point, two points; at what temperature; calibrator uncertainty;
   trim range in firmware or hardware.
5. **Environment**: self-heating, thermal gradients, supply noise, nearby switching.

## Process
1. **Spec and budget allocation** in `design/design.md`, sections 3 and 7. If accuracy is not stated, ask.
2. **Architecture** (`references/topologies.md`): sensing method, gain, reference, filter,
   ADC choice, number of gain ranges for the dynamic range.
3. **Worksheet**: copy `templates/analog.toml` to `design/analog/<channel>.toml`. Every term
   with `kind` (static, drift, noise, nonlinearity), `calibrated`, `source`. Add the SAR drive,
   TIA and range sections that apply. Run
   `python3 <plugin>/scripts/analog_check.py design/analog/<channel>.toml --policy design/policy.toml`
   and paste the summary. Shared values (gain, shunt, reference) go in the design ledger.
4. **Model the dynamics** with verifying-by-analysis: SPICE with vendor op-amp models for
   stability, settling and noise; check the model fails when Cf is removed.
5. **Layout constraints** to layout-for-performance: Kelvin connections, guard rings at
   high-impedance nodes, the filter C at the ADC pin, analog and switching return paths,
   thermal symmetry of ratio resistors.
6. **Test plan** to planning-bringup-and-test: noise at shorted input, gain and offset at the
   temperature extremes, step response, the calibration procedure itself.
7. **Report**: budget table (worst case and RSS), margin, UNVERIFIED terms with owners.

## Debugging a channel
Readings that are noisy and low together usually point at dynamics (ADC drive, settling,
kickback), not at noise sources. Before changing parts, run the one-variable tests in
`references/adc-drive.md` (sample rate, stiff source, probe the pin) and log them per
debugging-hardware. Fill the worksheet with the real ADC's datasheet values; generic "typical"
values make the diagnosis an estimate.

## Good and bad
Bad: "Worst case 0.47 % against 0.5 %, passes" (ADC error assumed). Good: "0.47 % with the
ADC term assumed at 3 LSB; the policy allows 0.4 %. FAIL until the MCU's ADC table is in;
options: external ADC, higher gain, or a temperature-compensated calibration."

Bad: "We calibrate at 25 C, so tolerance and tempco don't matter." Good: "Calibration removes
the 1.8 % tolerance (residual 0.02 %); the 0.82 % ratio drift remains: FAIL."

## Completion checklist
- [ ] Spec with requirement ID; every budget term with kind and source
- [ ] Worst case within the policy fraction of the spec; RSS reported beside it, not instead
- [ ] Calibration removes only static terms; trim range covers them
- [ ] ADC drive settles; TIA Cf has margin; bandwidth vs Nyquist stated
- [ ] Dynamic range: resolution at the minimum signal meets the spec, or a second range
- [ ] `analog_check.py`: 0 FAIL, summary pasted; SPICE for stability and settling

## Red flags
| Thought | Reality |
|---|---|
| "Assume the MCU ADC is ±3 LSB" | Read its datasheet table at temperature; often far worse than the bits suggest. |
| "Calibration takes care of it" | Only static terms at the calibration point. Drift and aging remain. |
| "RSS is 0.23 %, fine" | Report worst case against the policy fraction; RSS alongside. |
| "OPA-something, GBW about 50 MHz" | A value from memory makes stability UNVERIFIED. |
| "1 MHz bandwidth into 1 MSPS" | Content above fs/2 aliases. State the filter or the reason. |
| "Noise is tiny, so the 30 LSB spread is noise" | Check settling and kickback first. |
| "Cheaper resistors, same value" | Tempco, ratio tracking, aging and self-heating change. Re-run the budget. |
| "0.47 vs 0.5 is a pass" | The budget fraction exists for the terms you did not list. |

## References (read the one you need)
- `references/error-budget.md` - building the budget: terms, kinds, calibration, ratios, aging
- `references/adc-drive.md` - SAR kickback and settling, driver choice, filter, debug tests
- `references/topologies.md` - current sensing, TIA, instrumentation amps, references, ranges
