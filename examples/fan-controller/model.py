"""Current-limit and measurement model for the fan controller example (standard library only).

The MCU trips the current limit when the sense amplifier output crosses Vtrip.
"""
Vbus=24.0       # V, input rail
Rsense=0.02     # ohm, current-sense shunt (R1-R4 in parallel)
gain=10.0       # V/V, current-sense amplifier U4
Vtrip=2.0       # V, MCU comparator threshold
lsb=3.3/4096    # V, ADC step (12-bit ADC on 3.3 V)


def trip_current():
    return Vtrip / (Rsense * gain)


def current_resolution():
    return lsb / (Rsense * gain)


if __name__ == '__main__':
    print(f'current limit {trip_current():.2f} A, measurement step {current_resolution() * 1e3:.1f} mA')
