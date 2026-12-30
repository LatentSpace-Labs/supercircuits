#!/usr/bin/env python3
"""converter_check.py - worst-case worksheet for a buck, boost or flyback power stage.

    python3 <plugin>/scripts/converter_check.py design/converters/<rail>.toml [--policy design/policy.toml] [--json]

Reads one rail file (template: templates/converter.toml), evaluates every row at the worst corner
of input voltage, inductor tolerance and current limit, and prints a worksheet with PASS / FAIL /
UNVERIFIED per row. An input the check needs but the file does not give makes that row
UNVERIFIED, and so does a default used in its place (efficiency, inductor tolerance, rectifier drop
and ringing). Every part names its source. A key that is not in the template is bad input.
Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.

First it asks whether the stage can work at all: the duty cycle at the lowest input, with the voltage lost in
the switches and the inductor at full load, against what the controller can do (dmax, or toff_min). A buck whose input
falls below its output, or a boost whose input rises above it, FAILs there and gets no sizing rows.

Buck and boost are worked in continuous conduction. A flyback is worked in discontinuous conduction
(mode = "dcm") or continuous (mode = "ccm"); its keys are in templates/converter-flyback.toml.

What it does not do: loop stability. It places the poles and zeros and checks the crossover
against fsw and the RHP zero; phase and gain margin must come from a vendor model, a simulation
or a Bode measurement (designing-power-converters, references/compensation.md).

Python 3.11+, standard library only.
"""
import math, sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, rng, sourced  # noqa: E402

DEFAULTS = {  # used only when no policy file is given; each is also in templates/policy.toml [converters]
    'isat_margin': 0.2, 'inductor_current': 0.75, 'cap_voltage': 0.7, 'ton_min_margin': 1.25,
    'fc_max_fraction_fsw': 0.2, 'fc_max_fraction_rhpz': 0.25, 'tj_max_c': 115,
    'semiconductor_voltage': 0.8, 'phase_margin_min_deg': 45, 'gain_margin_min_db': 10,
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='converters', defaults=DEFAULTS, derating={
    'inductor_current': 'inductor_current', 'cap_voltage': 'capacitor_ceramic_voltage', 'tj_max_c': 'tj_max_c', 'semiconductor_voltage': 'semiconductor_voltage'})
KEYS = {
    '': 'name topology mode vin vin_transient vout iout_max iout_min iout_pulse fsw efficiency',
    'spec': 'ripple_pp load_step load_step_dv',
    'source': 'i_max',
    'controller': 'ton_min toff_min dmax skips_cycles ilim_peak_max ilim_peak_min ilim_valley_max cout_min cout_max',
    'inductor': 'l tol isat isat_hot irms_rated',
    'transformer': 'lp tol ns_np isat_hot irms_rated l_leak c_switch_node',
    'switch': 'vds vds_corner v_spike v_clamp',
    'rectifier': 'vf stack ring vrrm vrrm_corner',
    'cin': 'n c type retention v_rated esr irms_rated',
    'cout': 'n c type retention v_rated esr irms_rated',
    'input': 'hot_plug_checked',
    'loop': 'fc phase_margin_deg gain_margin_db',
    'losses': 'rds_ctrl_hot rds_sync_hot t_rise_fall t_fall qg v_drive v_body t_dead iq dcr_hot theta_ja ambient_max',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'share': 'efficiency controller.dmax cin.retention cout.retention inductor.tol transformer.tol',
    'celsius': 'losses.ambient_max',
    'henry': 'inductor.l transformer.lp transformer.l_leak',
    'farad': 'cin.c cout.c controller.cout_min controller.cout_max transformer.c_switch_node',
    'on-resistance': 'losses.rds_ctrl_hot losses.rds_sync_hot losses.dcr_hot cin.esr cout.esr',
    'pulse': 'controller.ton_min controller.toff_min losses.t_rise_fall losses.t_fall losses.t_dead',
    'switching': 'fsw',
    'kelvin per watt': 'losses.theta_ja',
    'any': 'loop.phase_margin_deg loop.gain_margin_db',        # below zero is a real result, and fails its limit
}

UNUSED = {      # keys of KEYS that this topology does not use: a limit given there would look checked, and is not
    'buck': 'mode vin_transient iout_min source.i_max controller.skips_cycles transformer switch rectifier losses.t_fall',
    'boost': 'mode vin_transient iout_min transformer switch rectifier losses.t_fall',
    'flyback': 'iout_pulse source.i_max inductor controller.toff_min losses.rds_sync_hot losses.t_rise_fall '
               'losses.qg losses.v_drive losses.v_body losses.t_dead losses.iq losses.dcr_hot',
}


def unused_rows(d, s):
    given = [k for k in UNUSED[d['topology']].split() if (k in d if '.' not in k else k.split('.')[1] in d.get(k.split('.')[0], {}))]
    if given:
        s.missing('values that no row uses', f'another check, or removal: a {d["topology"]} is not tested against {", ".join(given)}')


def duty_limit(d, fsw_max):
    """(highest duty the controller guarantees, where it comes from), or (None, '')."""
    ctl = d.get('controller', {})
    found = []
    if 'dmax' in ctl:
        found.append((float(ctl['dmax']), 'controller.dmax'))
    if 'toff_min' in ctl:
        found.append((1 - float(ctl['toff_min']) * fsw_max, f'1 - toff_min x {fsw_max / 1e3:g} kHz'))
    return min(found, default=(None, ''))


def can_work(d, s, io):
    """False if the stage cannot make its output at all: sizing it would only add rows that pass."""
    vin_min, vin_max = rng(d['vin'])
    vout, kind = float(d['vout']), d['topology']
    lo = d.get('losses', {})
    r_ctrl, r_sync, r_l = (float(lo.get(k, 0)) for k in ('rds_ctrl_hot', 'rds_sync_hot', 'dcr_hot'))
    lacks = [f'losses.{k}' for k in ('rds_ctrl_hot', 'rds_sync_hot', 'dcr_hot') if k not in lo]
    name = 'duty needed at Vin min, full load'
    if kind == 'buck':
        # volt-seconds: D (Vin - I Rctrl) = Vout + I Rl + (1 - D) I Rsync
        top, bottom = vout + io * (r_l + r_sync), vin_min - io * (r_ctrl - r_sync)
        duty = top / bottom if bottom > 0 else math.inf
        s.row('input above output', vin_min, 'V at Vin min', f'> {vout:g} V out', vin_min > vout, 'a buck can only step down')
        if vin_min <= vout:
            return False
        why = f'{io * (r_ctrl + r_l) * 1e3:.0f} mV lost in the switch and the inductor at {io:g} A'
    else:
        s.row('input below output', vin_max, 'V at Vin max', f'< {vout:g} V out', vin_max < vout,
              'a boost can only step up: above this the input runs straight through to the output')
        if vin_max >= vout:
            return False
        # with x = 1 - D and an inductor current of I / x: Vout x^2 - (Vin - I (Rsync - Rctrl)) x + I (Rl + Rctrl) = 0
        b = vin_min - io * (r_sync - r_ctrl)
        root = b * b - 4 * vout * io * (r_l + r_ctrl)
        duty = 1 - (b + math.sqrt(root)) / (2 * vout) if b > 0 and root >= 0 else math.inf
        why = f'with the losses in the switches and the inductor at {io:g} A out'
    if not duty < 1:
        s.row(name, None, '', '< 1', False, f'no duty cycle gives {vout:g} V from {vin_min:g} V: {why}')
        return False
    most, basis = duty_limit(d, rng(d['fsw'])[1])
    if most is None:
        s.missing(name, f'controller.dmax, the lowest guaranteed, or controller.toff_min, the longest minimum off-time ({duty:.3f} needed here' + (f', more with {", ".join(lacks)})' if lacks else ')'))
    else:
        ok = duty <= most
        s.row(name, round(duty, 3), '', f'<= {most:.3f} ({basis})', worksheet.tri(ok, not lacks),
              why + ('' if ok else ': the output falls out of regulation') + (f'; more than this, no {", ".join(lacks)}' if lacks else ''))
    return True


def limit_above_peak(d, s, ipk):
    least = d.get('controller', {}).get('ilim_peak_min')
    if least is not None:
        s.row('current limit above the peak it must allow', float(least), 'A', f'>= {ipk:.2f} A', float(least) >= ipk, 'below it the full load is not reached')


def assumed(d, s, eff_default):
    """Efficiency and inductor tolerance: conservative defaults, shown as UNVERIFIED rows."""
    if 'efficiency' in d:
        eff = float(d['efficiency'])
    else:
        eff = eff_default
        s.assume('efficiency', eff, '', 'efficiency, from the [losses] result or the datasheet curve')
    L = float(d['inductor']['l'])
    tol = d['inductor'].get('tol')
    if tol is None:
        tol = 0.2
        s.assume('inductor tolerance', tol, '', 'inductor.tol, from the inductor datasheet')
    return eff, L, L * (1 - float(tol))


def caps_effective(caps, v_dc, s, label):
    """Sum of n * C * retention at the DC bias. Retention must come from the vendor's DC-bias curve."""
    total, complete = 0.0, True
    for c in caps:
        n, C = int(c.get('n', 1)), float(c['c'])
        ret = c.get('retention')
        if ret is None and c.get('type', 'ceramic') == 'ceramic':
            s.missing(f'{label} {c.get("name", "")} effective C', 'retention at DC bias from the vendor curve')
            complete = False
        else:
            total += n * C * (1.0 if ret is None else float(ret))
        if s.need(f'{label} {c.get("name", "")} voltage use', c, ['v_rated']):
            frac = v_dc / float(c['v_rated'])
            s.row(f'{label} {c.get("name", "")} voltage use', round(frac, 3), 'x rating',
                  f'<= {P["cap_voltage"]}', frac <= P['cap_voltage'] + 1e-12, f'{v_dc:g} V on {c["v_rated"]} V')
    return total if complete else 0.0   # a partial sum would understate C and mislead every row built on it


def esr_parallel(caps):
    """(ESR of all of them in parallel, names of those that give none)."""
    lacks = [c.get('name', '?') for c in caps if 'esr' not in c]
    known = [(int(c.get('n', 1)), float(c['esr'])) for c in caps if 'esr' in c]
    if not known or any(r == 0 for _, r in known):
        return 0.0, lacks
    return 1 / sum(n / r for n, r in known), lacks


def cin_rows(d, s, vin_max, irms, dv_num):
    """Input capacitors: voltage use, ripple-current rating, capacitive ripple, hot-plug reminder."""
    cin = d.get('cin', [])
    if not cin:
        s.missing('Cin', 'a [[cin]] entry (part, voltage rating, retention at Vin max, ripple rating)')
        return
    rating = sum(int(c.get('n', 1)) * float(c['irms_rated']) for c in cin if 'irms_rated' in c)
    if rating:
        s.row('Cin RMS current', round(irms, 3), 'A', f'<= {rating:g} A rated', irms <= rating)
    else:
        s.row('Cin RMS current', round(irms, 3), 'A', "the capacitors' ripple rating", None, 'needs cin.irms_rated')
    cin_eff = caps_effective(cin, vin_max, s, 'Cin')
    if cin_eff:
        s.row('input ripple (capacitive)', round(dv_num / cin_eff * 1e3, 1), 'mV pp',
              note=f'Cin effective {cin_eff * 1e6:.2f} uF at {vin_max:g} V')
    if not sourced(d.get('input', {}), 'hot_plug_checked'):
        s.missing('input hot-plug ringing', 'input.hot_plug_checked = "<how>" (ceramic Cin on a cable rings toward '
                  '2 x Vin: damping bulk or TVS vs Vin abs max)')


def buck(d, s):
    vin_min, vin_max = rng(d['vin'])
    vout, io = float(d['vout']), float(d['iout_max'])
    io_pk = float(d.get('iout_pulse', io))
    fsw, fsw_max = rng(d['fsw'])   # [min, max]: ripple, peak current and loop at min, on-time at max
    if not can_work(d, s, io_pk):
        return
    eff, L, Lmin = assumed(d, s, 0.9)
    dmin, dmax = vout / vin_max, min(vout / (vin_min * eff), 1.0)
    di_max = (vin_max - vout) * dmin / (Lmin * fsw)
    s.row('duty range', [round(dmin, 3), round(dmax, 3)], '')
    s.row('ripple dI at Vin max, L min', round(di_max, 3), 'A pp', note=f'{di_max / io:.0%} of Iout')
    ipk = io_pk + di_max / 2
    irms = math.sqrt(io ** 2 + di_max ** 2 / 12)
    inductor_rows(d, s, ipk, irms, di_max)
    limit_above_peak(d, s, ipk)
    ton = dmin / fsw_max
    if 'ton_min' in d.get('controller', {}):
        tmin = float(d['controller']['ton_min'])
        s.row('on-time at Vin max', round(ton * 1e9, 1), 'ns', f'>= {P["ton_min_margin"]} x {tmin * 1e9:g} ns',
              ton >= P['ton_min_margin'] * tmin)
    else:
        s.missing('on-time at Vin max', f'controller.ton_min (on-time here is {ton * 1e9:.0f} ns)')
    # input capacitor RMS: worst duty in the range, maximum at D = 0.5
    dw = 0.5 if dmin <= 0.5 <= dmax else (dmin if abs(dmin - 0.5) < abs(dmax - 0.5) else dmax)
    cin_rows(d, s, vin_max, io * math.sqrt(dw * (1 - dw)), io * dw * (1 - dw) / fsw)
    ceff = output_rows(d, s, vout, di_max / (8 * fsw), di_max)
    loop_rows(d, s, L, ceff, fsw, rhpz=None)
    loss_rows(d, s, 'buck', vin_max, vout, io, irms, dmin, fsw)


def boost(d, s):
    vin_min, vin_max = rng(d['vin'])
    vout, io = float(d['vout']), float(d['iout_max'])
    io_pk = float(d.get('iout_pulse', io))
    fsw, fsw_max = rng(d['fsw'])
    if not can_work(d, s, io_pk):
        return
    eff, L, Lmin = assumed(d, s, 0.88)
    dmax = 1 - vin_min * eff / vout
    dmin = max(1 - vin_max / vout, 0.0)
    s.row('duty range', [round(dmin, 3), round(dmax, 3)], '')
    cand = [v for v in (vin_min, vin_max, vout / 2) if vin_min <= v <= vin_max]
    di_max = max(v * (1 - v / vout) / (Lmin * fsw) for v in cand)
    di_at_min = vin_min * dmax / (Lmin * fsw)
    iin = io_pk * vout / (vin_min * eff)
    s.row('input current at Vin min', round(iin, 3), 'A', note='at the pulse current' if io_pk != io else '')
    src = d.get('source', {})
    if 'i_max' in src:
        s.row('source current', round(iin, 3), 'A', f'<= {src["i_max"]} A', iin <= float(src['i_max']),
              src.get('note', ''))
    else:
        s.missing('source current', f'source.i_max (the boost draws {iin:.2f} A at Vin min)')
    s.row('ripple dI, worst over Vin, L min', round(di_max, 3), 'A pp')
    ipk = iin + di_at_min / 2
    irms = math.sqrt((io * vout / (vin_min * eff)) ** 2 + di_at_min ** 2 / 12)
    inductor_rows(d, s, ipk, irms, di_at_min)
    limit_above_peak(d, s, ipk)
    if 'ton_min' in d.get('controller', {}):
        ton, tmin, skips = (1 - vin_max / vout) / fsw_max, float(d['controller']['ton_min']), sourced(d['controller'], 'skips_cycles')
        s.row('on-time at Vin max', round(ton * 1e9, 1), 'ns', None if skips else f'>= {P["ton_min_margin"]} x {tmin * 1e9:g} ns',
              None if skips else ton >= P['ton_min_margin'] * tmin, f'below the minimum it skips cycles ({d["controller"]["skips_cycles"]})' if skips
              else 'below it the output rises, unless the controller skips cycles: controller.skips_cycles = "<how>"')
    # in a boost the inductor ripple flows in Cin: RMS dI / sqrt(12), ripple dI / (8 fsw C)
    cin_rows(d, s, vin_max, di_max / math.sqrt(12), di_max / (8 * fsw))
    icout = io * math.sqrt(dmax / (1 - dmax))
    s.row('Cout RMS current', round(icout, 3), 'A', note='at Vin min')
    ceff = output_rows(d, s, vout, io_pk * dmax / fsw, ipk)
    rhpz = vout * (1 - dmax) ** 2 / (2 * math.pi * L * io_pk)
    s.row('RHP zero at Vin min, Iout max', round(rhpz / 1e3, 2), 'kHz')
    loop_rows(d, s, L, ceff, fsw, rhpz=rhpz)
    loss_rows(d, s, 'boost', vin_min, vout, iin, irms, dmax, fsw)


def voltage_row(s, name, volts, part, key, note):
    """A semiconductor's voltage against its rating at the worst temperature: a MOSFET loses breakdown voltage when cold."""
    at_corner, at_25 = part.get(f'{key}_corner'), part.get(key)
    lim = P['semiconductor_voltage']
    if at_corner is None:
        s.missing(name, f'{key}_corner: the rating at the coldest or hottest operating temperature, whichever is lower '
                        f'({volts:.0f} V here' + (f'; only the 25 C value {at_25:g} V is given)' if at_25 else ')'))
    else:
        s.row(name, round(volts, 1), 'V', f'<= {lim} x {float(at_corner):g} V', volts <= lim * float(at_corner), note)


def flyback(d, s):
    vin_min, vin_max = rng(d['vin'])
    vout, io = float(d['vout']), float(d['iout_max'])
    f, f_max = rng(d['fsw'])
    tr, ctl, sw, rect = d['transformer'], d.get('controller', {}), d.get('switch', {}), d.get('rectifier', {})
    d = {**d, 'inductor': {'l': tr['lp'], **({'tol': tr['tol']} if 'tol' in tr else {}), **{k: tr[k] for k in ('isat_hot', 'irms_rated') if k in tr}}}
    eff, L, Lmin = assumed(d, s, 0.8)
    Lmax = 2 * L - Lmin
    n, vf, stack = float(tr['ns_np']), float(rect.get('vf', 0.7)), int(rect.get('stack', 1))
    for key, value, what in (('vf', 0.7, 'V'), ('ring', 1.2, 'x')):
        if key not in rect:
            s.assume(f'rectifier.{key}', value, what, f'rectifier.{key}, ' + ('from the datasheet' if key == 'vf' else 'from a simulation or a measurement'))
    p_in = vout * io / eff
    vr = (vout + stack * vf) / n                                           # output reflected to the primary
    s.row('reflected output voltage', round(vr, 1), 'V')
    mode = d.get('mode', 'dcm')
    if mode == 'dcm':
        def duty(l, fs, v):
            return math.sqrt(2 * p_in * l * fs) / v
        ipk = math.sqrt(2 * p_in / (Lmin * f))
        d1, d2 = duty(Lmax, f_max, vin_min), duty(Lmax, f_max, vr)
        s.row('conduction, on + demagnetising, Vin min', round(d1 + d2, 3), 'of period', '<= 0.95', d1 + d2 <= 0.95,
              'above 1 it is continuous: other peak current, and a right-half-plane zero')
        di = ipk
        irms = ipk * math.sqrt(duty(Lmin, f, vin_min) / 3)
        irms_s = ipk / n * math.sqrt(duty(Lmin, f, vr) / 3)
        ton = duty(Lmin, f_max, vin_max) / f_max
        d_off = duty(Lmin, f, vr)
        rhpz = None
    elif mode == 'ccm':
        d1 = vr / (vin_min + vr)
        di = vin_min * d1 / (Lmin * f)
        mid = p_in / (vin_min * d1)
        ipk = mid + di / 2
        s.row('lowest primary current, Vin min', round(mid - di / 2, 3), 'A', '> 0', mid > di / 2, 'at or below 0 it is discontinuous: use mode = "dcm"')
        irms = math.sqrt(d1 * (mid ** 2 + di ** 2 / 12))
        irms_s = math.sqrt((1 - d1) * (mid ** 2 + di ** 2 / 12)) / n
        ton = vr / (vin_max + vr) / f_max
        d_off = 1 - d1
        rhpz = vout / io * (1 - d1) ** 2 / (2 * math.pi * d1 * Lmax * n ** 2)
        s.row('RHP zero at Vin min, Iout max', round(rhpz / 1e3, 2), 'kHz')
    else:
        raise ValueError(f'mode must be dcm or ccm, not {mode!r}')
    if 'dmax' in ctl:
        s.row('duty at Vin min', round(d1, 3), '', f'<= {ctl["dmax"]} (controller, lowest)', d1 <= float(ctl['dmax']))
    else:
        s.missing('duty at Vin min', f'controller.dmax, the lowest guaranteed (duty here is {d1:.2f})')
    s.row('peak primary current', round(ipk, 3), 'A')
    if 'ilim_peak_min' in ctl:
        s.row('current limit above the peak it must allow', float(ctl['ilim_peak_min']), 'A', f'>= {ipk:.2f} A', float(ctl['ilim_peak_min']) >= ipk, 'below it full power is not reached at Vin min')
    else:
        s.missing('current limit above the peak it must allow', f'controller.ilim_peak_min (peak here is {ipk:.2f} A)')
    inductor_rows(d, s, ipk, irms, di)
    for r in s.rows:
        r['note'] = r['note'].replace('inductor.', 'transformer.')
    s.row('secondary RMS current', round(irms_s, 4), 'A')
    if 'ton_min' in ctl:
        t = float(ctl['ton_min'])
        s.row('on-time at Vin max, full load', round(ton * 1e9, 1), 'ns', f'>= {P["ton_min_margin"]} x {t * 1e9:g} ns', ton >= P['ton_min_margin'] * t)
        least = 0.5 * (vin_max * t) ** 2 / Lmin * f_max
        if sourced(ctl, 'skips_cycles'):
            s.row('power of the shortest pulses, Vin max', round(least, 3), 'W', note=f'below this it skips cycles ({ctl["skips_cycles"]}): check ripple there, and the current into a short')
        elif 'iout_min' in d:
            s.row('power of the shortest pulses, Vin max', round(least, 3), 'W', f'<= {vout * float(d["iout_min"]):g} W least load', least <= vout * float(d['iout_min']),
                  'above the least load the output rises, and a short cannot be limited')
        else:
            s.missing('light load and output short', f'iout_min, or controller.skips_cycles = "<how>": the shortest pulses alone deliver {least:.2f} W at Vin max')
    else:
        s.missing('on-time at Vin max', f'controller.ton_min (on-time here is {ton * 1e9:.0f} ns)')
    v_t = float(d.get('vin_transient', vin_max))
    if 'v_spike' in sw:
        voltage_row(s, 'switch voltage', v_t + vr + float(sw['v_spike']), sw, 'vds', f'{v_t:g} V in + {vr:.0f} V reflected + {float(sw["v_spike"]):g} V spike')
    else:
        s.missing('switch voltage', f'switch.v_spike from the clamp design or a simulation ({v_t + vr:.0f} V without it)')
    voltage_row(s, 'rectifier reverse voltage', (vout + v_t * n) / stack * float(rect.get('ring', 1.2)), rect, 'vrrm', f'{stack} in the stack, x {rect.get("ring", 1.2)} for ringing')
    if 'l_leak' in tr and 'v_clamp' in sw:
        vc = float(sw['v_clamp'])
        if vc <= vr:
            s.row('clamp voltage above reflected voltage', vc, 'V', f'> {vr:.0f} V', False, 'at or below it the clamp takes the energy meant for the output')
        else:
            s.row('loss in the leakage clamp', round(0.5 * float(tr['l_leak']) * ipk ** 2 * f_max * vc / (vc - vr), 3), 'W')
    else:
        s.missing('loss in the leakage clamp', 'transformer.l_leak (measured or from the winder) and switch.v_clamp')
    if 'c_switch_node' in tr:
        s.row('loss ringing in the winding capacitance', round(0.5 * float(tr['c_switch_node']) * (vin_max + vr) ** 2 * f_max, 3), 'W', note='capacitance seen at the switch: secondary capacitance x (Ns/Np)^2')
    else:
        s.missing('loss ringing in the winding capacitance', 'transformer.c_switch_node = primary capacitance + secondary capacitance x (Ns/Np)^2 + switch Coss; large in a step-up')
    iin = p_in / vin_min
    cin_rows(d, s, vin_max, math.sqrt(max(irms ** 2 - iin ** 2, 0)), iin * (1 - d1) / f)
    ceff = output_rows(d, s, vout, io * (1 - d_off) / f, ipk / n)
    if ceff:
        s.row('output pole at full load', round(1 / (math.pi * vout / io * ceff), 1), 'Hz', note='current mode, discontinuous; it moves down with the load')
    loop_rows(d, s, None, ceff, f, rhpz)
    lo = d.get('losses', {})
    if 'theta_ja' in lo and 'ambient_max' in lo and 'rds_ctrl_hot' in lo and 't_fall' in lo:
        cond, off = irms ** 2 * float(lo['rds_ctrl_hot']), 0.5 * (vin_max + vr) * ipk * float(lo['t_fall']) * f_max
        tj = float(lo['ambient_max']) + (cond + off) * float(lo['theta_ja'])
        s.row('switch junction temperature', round(tj, 1), 'C', f'<= {P["tj_max_c"]} C', tj <= P['tj_max_c'], f'conduction {cond:.3f} W, turn-off {off:.3f} W')
    else:
        s.missing('switch junction temperature', '[losses] rds_ctrl_hot, t_fall, theta_ja and ambient_max')
    s.missing('transformer flux and temperature', 'a transformer report: peak flux at the current limit, core and winding loss, hot spot')


def inductor_rows(d, s, ipk, irms, di):
    ind = d['inductor']
    lim = d.get('controller', {})
    if 'isat_hot' in ind:
        isat, src = float(ind['isat_hot']), 'Isat at max temperature'
    else:
        isat, src = None, ('only a 25 C Isat given' if 'isat' in ind else 'no Isat given')
    need = ipk * (1 + P['isat_margin'])
    if isat is not None:
        s.row('L peak current, normal', round(ipk, 3), 'A', f'Isat_hot {isat:g} A / (1 + {P["isat_margin"]})',
              need <= isat, src)
    else:
        s.missing('L peak current, normal', f'inductor.isat_hot ({src}; peak here is {ipk:.2f} A)')
    # current limit: peak limit, or valley limit + ripple
    if 'ilim_peak_max' in lim:
        ifault, how = float(lim['ilim_peak_max']), 'peak limit max'
    elif 'ilim_valley_max' in lim:
        ifault, how = float(lim['ilim_valley_max']) + di, 'valley limit max + ripple'
    else:
        ifault, how = None, ''
    if ifault is None:
        s.missing('L peak current in current limit', 'controller.ilim_peak_max or ilim_valley_max (datasheet max, not typ)')
    elif isat is None:
        s.missing('L peak current in current limit', f'inductor.isat_hot ({how} = {ifault:.2f} A)')
    else:
        s.row('L peak current in current limit', round(ifault, 3), 'A', f'<= Isat_hot {isat:g} A', ifault <= isat, how)
    if 'irms_rated' in ind:
        s.row('L RMS current', round(irms, 3), 'A', f'<= {P["inductor_current"]} x {ind["irms_rated"]} A',
              irms <= float(ind['irms_rated']) * P['inductor_current'])
    else:
        s.missing('L RMS current', f'inductor.irms_rated (RMS here is {irms:.2f} A)')


def output_rows(d, s, vout, dv_cap_num, i_esr):
    """Ripple and load step. Returns the effective output capacitance, 0 if it is not known."""
    cout = d.get('cout', [])
    ceff = caps_effective(cout, vout, s, 'Cout')
    if not ceff:
        s.missing('output ripple', 'cout with retention at DC bias')
        return 0.0
    esr, no_esr = esr_parallel(cout)
    dv = dv_cap_num / ceff + i_esr * esr
    spec = d.get('spec', {})
    lim = spec.get('ripple_pp')
    note = f'Cout effective {ceff * 1e6:.1f} uF at {vout:g} V'
    if no_esr:
        note += f'; more than this, no cout.esr for {", ".join(no_esr)}'
    if lim:
        s.row('output ripple', round(dv * 1e3, 2), 'mV pp', f'<= {lim * 1e3:g} mV', worksheet.tri(dv <= lim, not no_esr), note)
    else:
        s.row('output ripple', round(dv * 1e3, 2), 'mV pp', 'spec.ripple_pp', None, note + '; needs spec.ripple_pp')
    # load step, first order: dV = dI / (2 pi fc C)
    step, fc = spec.get('load_step'), d.get('loop', {}).get('fc')
    if step and fc:
        dvs = float(step) / (2 * math.pi * float(fc) * ceff)
        lim = spec.get('load_step_dv')
        s.row('load-step deviation (estimate)', round(dvs * 1e3, 1), 'mV', f'<= {lim * 1e3:g} mV' if lim else 'spec.load_step_dv',
              (dvs <= lim) if lim else None, 'first order; confirm by simulation or bench')
    elif step:
        s.missing('load-step deviation', 'loop.fc (planned crossover)')
    else:
        s.missing('load-step deviation', 'spec.load_step and spec.load_step_dv')
    return ceff


def loop_rows(d, s, L, ceff, fsw, rhpz):
    lp = d.get('loop', {})
    if ceff and L:
        f0 = 1 / (2 * math.pi * math.sqrt(L * ceff))
        s.row('LC double pole', round(f0 / 1e3, 2), 'kHz', note='voltage mode: compensation zeros go near here')
        esr, no_esr = esr_parallel(d.get('cout', []))
        if esr and not no_esr:
            s.row('ESR zero', round(1 / (2 * math.pi * esr * ceff) / 1e3, 2), 'kHz')
    ctl = d.get('controller', {})
    lo, hi = ctl.get('cout_min'), ctl.get('cout_max')
    if (lo or hi) and ceff:
        lim = ' and '.join(x for x in (lo and f'>= {lo * 1e6:g} uF', hi and f'<= {hi * 1e6:g} uF') if x)
        s.row('Cout effective vs controller range', round(ceff * 1e6, 1), 'uF', lim,
              (lo is None or ceff >= lo) and (hi is None or ceff <= hi),
              'internal compensation is only stable inside this range' + ('' if hi else '; no maximum given: all rail capacitance counts'))
    fc = lp.get('fc')
    if fc:
        fc = float(fc)
        s.row('crossover vs fsw min', round(fc / fsw, 3), 'x fsw', f'<= {P["fc_max_fraction_fsw"]}',
              fc / fsw <= P['fc_max_fraction_fsw'])
        if rhpz:
            s.row('crossover vs RHP zero', round(fc / rhpz, 3), 'x fRHPZ', f'<= {P["fc_max_fraction_rhpz"]}',
                  fc / rhpz <= P['fc_max_fraction_rhpz'])
    pm, src = lp.get('phase_margin_deg'), lp.get('margin_source')
    if pm is None or not sourced(lp, 'margin_source') or str(src).lower().startswith(('hand', 'scaled')):
        s.missing('phase margin at all corners', 'loop.phase_margin_deg (worst corner) and loop.margin_source = '
                  'vendor tool, simulation or Bode measurement file')
    else:
        s.row('phase margin (worst corner)', float(pm), 'deg', f'>= {P["phase_margin_min_deg"]}',
              float(pm) >= P['phase_margin_min_deg'], str(src))
        gm = lp.get('gain_margin_db')
        if gm is not None:
            s.row('gain margin (worst corner)', float(gm), 'dB', f'>= {P["gain_margin_min_db"]}',
                  float(gm) >= P['gain_margin_min_db'], str(src))


LOSSES = ['rds_ctrl_hot', 'rds_sync_hot', 't_rise_fall', 'qg', 'v_drive', 't_dead', 'iq', 'dcr_hot']


def loss_rows(d, s, kind, vin, vout, i_sw, irms_l, duty, fsw):
    lo = d.get('losses')
    if not lo:
        s.missing('losses and Tj', 'a [losses] table (rds_ctrl_hot, rds_sync_hot, t_rise_fall, qg, v_drive, '
                  't_dead, iq, dcr_hot, theta_ja, ambient_max)')
        return
    lacks = [k for k in LOSSES if k not in lo]
    if lacks:       # what is known is still a lower bound: it can fail, but not pass
        s.missing('all losses', 'losses.' + ', '.join(lacks) + ' (0 only where there is none, e.g. qg = 0 when the gate loss is in iq)')
    # control switch conducts for D, synchronous switch for 1 - D (both topologies)
    p_hs = i_sw ** 2 * float(lo.get('rds_ctrl_hot', 0)) * duty
    p_ls = i_sw ** 2 * float(lo.get('rds_sync_hot', 0)) * (1 - duty)
    v_sw = vin if kind == 'buck' else vout
    p_sw = 0.5 * v_sw * i_sw * float(lo.get('t_rise_fall', 0)) * fsw
    p_g = 2 * float(lo.get('qg', 0)) * float(lo.get('v_drive', 0)) * fsw
    if 'v_body' not in lo and lo.get('t_dead'):
        s.assume('body diode drop', 0.7, 'V', 'losses.v_body, from the datasheet (GaN: several volts)')
    p_dt = float(lo.get('v_body', 0.7)) * i_sw * 2 * float(lo.get('t_dead', 0)) * fsw
    p_q = float(lo.get('iq', 0)) * vin
    p_ic = p_hs + p_ls + p_sw + p_g + p_dt + p_q
    p_dcr = irms_l ** 2 * float(lo.get('dcr_hot', 0))
    s.row('loss in switches and IC' + (', at least' if lacks else ''), round(p_ic, 3), 'W',
          note=f'cond {p_hs + p_ls:.3f}, sw {p_sw:.3f}, gate {p_g:.3f}, dead {p_dt:.3f}, Iq {p_q:.3f}')
    if 'dcr_hot' in lo:
        s.row('loss in inductor DCR', round(p_dcr, 3), 'W', note='core loss not included: use the vendor tool')
    pout = vout * float(d['iout_max'])
    if not lacks:
        s.row('efficiency (from these losses)', round(pout / (pout + p_ic + p_dcr), 3), '',
              note='core loss and capacitor ESR loss not included')
    if 'theta_ja' in lo and 'ambient_max' in lo:
        tj = float(lo['ambient_max']) + p_ic * float(lo['theta_ja'])
        s.row('IC junction temperature', round(tj, 1), 'C', f'<= {P["tj_max_c"]} C', worksheet.tri(tj <= P['tj_max_c'], not lacks),
              f'theta_ja {lo["theta_ja"]} C/W: board-specific, check the datasheet test board' + ('; hotter than this, losses are missing' if lacks else ''))
    else:
        s.missing('IC junction temperature', 'losses.theta_ja and losses.ambient_max')


def check(d):
    kinds = {'buck': buck, 'boost': boost, 'flyback': flyback}
    if d['topology'] not in kinds:
        raise ValueError(f'topology {d["topology"]!r}: use {", ".join(kinds)}')
    s = Sheet()
    kinds[d['topology']](d, s)
    unused_rows(d, s)
    s.sources([(k, d[k]) for k in ('controller', 'inductor', 'transformer', 'switch', 'rectifier', 'losses') if k in d]
              + [(f'{k} {c.get("name", i)}', c) for k in ('cin', 'cout') for i, c in enumerate(d.get(k, []), 1)])
    return s


def main(argv=None):
    return worksheet.run('converter_check', 'Converter worksheet', __doc__, KEYS, RANGES, P, load_policy, check, argv)


if __name__ == '__main__':
    sys.exit(main())
