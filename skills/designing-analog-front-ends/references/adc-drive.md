# Driving a SAR ADC

## Kickback and settling
When acquisition starts, the sampling capacitor Cs connects to the pin and shares charge with
the filter capacitor C. The step is up to Vref x Cs / (C + Cs) (full reset; less if the ADC
keeps the previous sample). It must settle to 1/2 LSB within the acquisition time:
t_acq / (R x C) >= ln(step / (LSB / 2)). The checker uses the full-reset step: conservative.

- C at least about 20 x Cs (C0G, at the pin, to the ADC ground) keeps the step small.
- R isolates the driver from C (stability) and sets the filter; small R (tens of ohms) for
  fast SAR ADCs. The vendor's recommended driver circuit is the starting point: cite it.
- The driver needs bandwidth and low output impedance at the kickback frequency, rail headroom,
  and noise below the ADC's.
- Lower the sample rate or lengthen acquisition if the driver cannot be changed.

## Debug tests (one variable each)
1. Same DC input at full and at one-tenth the sample rate: error and spread drop sharply ->
   drive or settling.
2. Drive the pin from a stiff source (divider with a large C, no series R): still noisy ->
   reference, grounding, digital coupling.
3. Probe the pin with a short ground spring: see the kickback dip and its recovery.
4. Short the input at the source: noise of the chain alone.
5. Check the reference pin decoupling and the activity of the digital bus during conversion.
