#!/usr/bin/env python3
"""converter_check.py - worst-case worksheet for a buck, boost or flyback power stage.

    python3 <plugin>/scripts/converter_check.py design/converters/<rail>.toml [--policy design/policy.toml] [--json]

Reads one rail file (template: templates/converter.toml), evaluates every row at the worst corner
of input voltage, inductor tolerance and current limit, and prints a worksheet with PASS / FAIL /
UNVERIFIED per row. An input the check needs but the file does not give makes that row
UNVERIFIED; the only defaults (efficiency, inductor tolerance) are printed as rows of their own.
Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.

Buck and boost are worked in continuous conduction. A flyback is worked in discontinuous conduction
(mode = "dcm") or continuous (mode = "ccm"); its keys are in templates/converter-flyback.toml.

What it does not do: loop stability. It places the poles and zeros and checks the crossover
against fsw and the RHP zero; phase and gain margin must come from a vendor model, a simulation
or a Bode measurement (designing-power-converters, references/compensation.md).

Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

DEFAULTS = {  # used only when no policy file is given; each is also in templates/policy.toml [converters]
    'isat_margin': 0.2, 'inductor_current': 0.75, 'cap_voltage': 0.7, 'ton_min_margin': 1.25,
    'fc_max_fraction_fsw': 0.2, 'fc_max_fraction_rhpz': 0.25, 'tj_max_c': 115,
    'semiconductor_voltage': 0.8, 'phase_margin_min_deg': 45, 'gain_margin_min_db': 10,
}
P = dict(DEFAULTS)


class Sheet:
    def __init__(self):
        self.rows = []
        self.ceff = None

    def row(self, name, value, unit, limit=None, ok=None, note=''):
        status = 'INFO' if ok is None and limit is None else ('UNVERIFIED' if ok is None else ('PASS' if ok else 'FAIL'))
        self.rows.append({'row': name, 'value': value, 'unit': unit, 'limit': limit, 'status': status, 'note': note})

    def missing(self, name, what):
        self.rows.append({'row': name, 'value': None, 'unit': '', 'limit': None, 'status': 'UNVERIFIED',
                          'note': f'needs {what}'})


def rng(v):
    """[min, max] or a single number -> (min, max)."""
    if isinstance(v, (list, tuple)):
        return float(min(v)), float(max(v))
    return float(v), float(v)


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    prof = data.get('project', {}).get('derating_profile', 'industrial')
    der = data.get('derating', {}).get(prof, {})
    p['inductor_current'] = der.get('inductor_current', p['inductor_current'])
    p['cap_voltage'] = der.get('capacitor_ceramic_voltage', p['cap_voltage'])
    p['tj_max_c'] = der.get('tj_max_c', p['tj_max_c'])
    p['semiconductor_voltage'] = der.get('semiconductor_voltage', p['semiconductor_voltage'])
    p.update({k: v for k, v in data.get('converters', {}).items() if k in DEFAULTS})
    return p, f'{path} (profile {prof})'


def assumed(d, s, eff_default):
    """Efficiency and inductor tolerance: conservative defaults, shown as rows so they are not silent."""
    if 'efficiency' in d:
        eff = float(d['efficiency'])
    else:
        eff = eff_default
        s.row('efficiency (assumed)', eff, '', note='not given: replace with the [losses] result or the datasheet curve')
    L = float(d['inductor']['l'])
    tol = d['inductor'].get('tol')
    if tol is None:
        tol = 0.2
        s.row('inductor tolerance (assumed)', tol, '', note='not given: take it from the inductor datasheet')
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
        if 'v_rated' in c:
            frac = v_dc / float(c['v_rated'])
            s.row(f'{label} {c.get("name", "")} voltage use', round(frac, 3), 'x rating',
                  f'<= {P["cap_voltage"]}', frac <= P['cap_voltage'] + 1e-12, f'{v_dc:g} V on {c["v_rated"]} V')
    return total if complete else 0.0   # a partial sum would understate C and mislead every row built on it


def esr_parallel(caps):
    g = sum(int(c.get('n', 1)) / float(c['esr']) for c in caps if c.get('esr'))
    return 1 / g if g else 0.0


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
        s.row('Cin RMS current', round(irms, 3), 'A', note="compare with the capacitors' ripple rating")
    cin_eff = caps_effective(cin, vin_max, s, 'Cin')
    if cin_eff:
        s.row('input ripple (capacitive)', round(dv_num / cin_eff * 1e3, 1), 'mV pp',
              note=f'Cin effective {cin_eff * 1e6:.2f} uF at {vin_max:g} V')
    if not d.get('input', {}).get('hot_plug_checked'):
        s.missing('input hot-plug ringing', 'input.hot_plug_checked = "<how>" (ceramic Cin on a cable rings toward '
                  '2 x Vin: damping bulk or TVS vs Vin abs max)')


def buck(d, s):
    vin_min, vin_max = rng(d['vin'])
    vout, io = float(d['vout']), float(d['iout_max'])
    io_pk = float(d.get('iout_pulse', io))
    fsw, fsw_max = rng(d['fsw'])   # [min, max]: ripple, peak current and loop at min, on-time at max
    eff, L, Lmin = assumed(d, s, 0.9)
    dmin, dmax = vout / vin_max, min(vout / (vin_min * eff), 1.0)
    di_max = (vin_max - vout) * dmin / (Lmin * fsw)
    s.row('duty range', [round(dmin, 3), round(dmax, 3)], '')
    s.row('ripple dI at Vin max, L min', round(di_max, 3), 'A pp', note=f'{di_max / io:.0%} of Iout')
    ipk = io_pk + di_max / 2
    irms = math.sqrt(io ** 2 + di_max ** 2 / 12)
    inductor_rows(d, s, ipk, irms, di_max)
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
    output_rows(d, s, vout, di_max / (8 * fsw), di_max)
    loop_rows(d, s, L, fsw, rhpz=None)
    loss_rows(d, s, 'buck', vin_max, vout, io, irms, dmin, fsw)


def boost(d, s):
    vin_min, vin_max = rng(d['vin'])
    vout, io = float(d['vout']), float(d['iout_max'])
    io_pk = float(d.get('iout_pulse', io))
    fsw, fsw_max = rng(d['fsw'])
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
    # in a boost the inductor ripple flows in Cin: RMS dI / sqrt(12), ripple dI / (8 fsw C)
    cin_rows(d, s, vin_max, di_max / math.sqrt(12), di_max / (8 * fsw))
    icout = io * math.sqrt(dmax / (1 - dmax))
    s.row('Cout RMS current', round(icout, 3), 'A', note='at Vin min')
    output_rows(d, s, vout, io_pk * dmax / fsw, ipk)
    rhpz = vout * (1 - dmax) ** 2 / (2 * math.pi * L * io_pk)
    s.row('RHP zero at Vin min, Iout max', round(rhpz / 1e3, 2), 'kHz')
    loop_rows(d, s, L, fsw, rhpz=rhpz)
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
    inductor_rows(d, s, ipk, irms, di)
    for r in s.rows:
        r['note'] = r['note'].replace('inductor.', 'transformer.')
    s.row('secondary RMS current', round(irms_s, 4), 'A')
    if 'ton_min' in ctl:
        t = float(ctl['ton_min'])
        s.row('on-time at Vin max, full load', round(ton * 1e9, 1), 'ns', f'>= {P["ton_min_margin"]} x {t * 1e9:g} ns', ton >= P['ton_min_margin'] * t)
        least = 0.5 * (vin_max * t) ** 2 / Lmin * f_max
        if ctl.get('skips_cycles'):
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
    output_rows(d, s, vout, io * (1 - d_off) / f, ipk / n)
    if s.ceff:
        s.row('output pole at full load', round(1 / (math.pi * vout / io * s.ceff), 1), 'Hz', note='current mode, discontinuous; it moves down with the load')
    loop_rows(d, s, None, f, rhpz)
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
    cout = d.get('cout', [])
    ceff = caps_effective(cout, vout, s, 'Cout')
    if not ceff:
        s.missing('output ripple', 'cout with retention at DC bias')
        return
    s.ceff = ceff
    dv = dv_cap_num / ceff + i_esr * esr_parallel(cout)
    spec = d.get('spec', {})
    lim = spec.get('ripple_pp')
    note = f'Cout effective {ceff * 1e6:.1f} uF at {vout:g} V'
    if lim:
        s.row('output ripple', round(dv * 1e3, 2), 'mV pp', f'<= {lim * 1e3:g} mV', dv <= lim, note)
    else:
        s.row('output ripple', round(dv * 1e3, 2), 'mV pp', note=note + '; needs spec.ripple_pp')
        s.rows[-1]['status'] = 'UNVERIFIED'
    # load step, first order: dV = dI / (2 pi fc C)
    step, fc = spec.get('load_step'), d.get('loop', {}).get('fc')
    if step and fc:
        dvs = float(step) / (2 * math.pi * float(fc) * ceff)
        lim = spec.get('load_step_dv')
        s.row('load-step deviation (estimate)', round(dvs * 1e3, 1), 'mV', f'<= {lim * 1e3:g} mV' if lim else None,
              (dvs <= lim) if lim else None, 'first order; confirm by simulation or bench')
    elif step:
        s.missing('load-step deviation', 'loop.fc (planned crossover)')
    else:
        s.missing('load-step deviation', 'spec.load_step and spec.load_step_dv')


def loop_rows(d, s, L, fsw, rhpz):
    lp = d.get('loop', {})
    ceff = s.ceff
    if ceff and L:
        f0 = 1 / (2 * math.pi * math.sqrt(L * ceff))
        s.row('LC double pole', round(f0 / 1e3, 2), 'kHz', note='voltage mode: compensation zeros go near here')
        esr = esr_parallel(d.get('cout', []))
        if esr:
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
    if pm is None or not src or str(src).lower().startswith(('estimate', 'assum', 'hand', 'scaled')):
        s.missing('phase margin at all corners', 'loop.phase_margin_deg (worst corner) and loop.margin_source = '
                  'vendor tool, simulation or Bode measurement file')
    else:
        s.row('phase margin (worst corner)', float(pm), 'deg', f'>= {P["phase_margin_min_deg"]}',
              float(pm) >= P['phase_margin_min_deg'], str(src))
        gm = lp.get('gain_margin_db')
        if gm is not None:
            s.row('gain margin (worst corner)', float(gm), 'dB', f'>= {P["gain_margin_min_db"]}',
                  float(gm) >= P['gain_margin_min_db'], str(src))


def loss_rows(d, s, kind, vin, vout, i_sw, irms_l, duty, fsw):
    lo = d.get('losses')
    if not lo:
        s.missing('losses and Tj', 'a [losses] table (rds_ctrl_hot, rds_sync_hot, t_rise_fall, qg, v_drive, '
                  'dcr_hot, theta_ja, ambient_max)')
        return
    # control switch conducts for D, synchronous switch for 1 - D (both topologies)
    p_hs = i_sw ** 2 * float(lo.get('rds_ctrl_hot', 0)) * duty
    p_ls = i_sw ** 2 * float(lo.get('rds_sync_hot', 0)) * (1 - duty)
    v_sw = vin if kind == 'buck' else vout
    p_sw = 0.5 * v_sw * i_sw * float(lo.get('t_rise_fall', 0)) * fsw
    p_g = 2 * float(lo.get('qg', 0)) * float(lo.get('v_drive', 0)) * fsw
    p_dt = float(lo.get('v_body', 0.7)) * i_sw * 2 * float(lo.get('t_dead', 0)) * fsw
    p_q = float(lo.get('iq', 0)) * vin
    p_ic = p_hs + p_ls + p_sw + p_g + p_dt + p_q
    p_dcr = irms_l ** 2 * float(lo.get('dcr_hot', 0))
    s.row('loss in switches and IC', round(p_ic, 3), 'W',
          note=f'cond {p_hs + p_ls:.3f}, sw {p_sw:.3f}, gate {p_g:.3f}, dead {p_dt:.3f}, Iq {p_q:.3f}')
    s.row('loss in inductor DCR', round(p_dcr, 3), 'W', note='core loss not included: use the vendor tool')
    pout = vout * float(d['iout_max'])
    s.row('efficiency (from these losses)', round(pout / (pout + p_ic + p_dcr), 3), '',
          note='core loss and capacitor ESR loss not included')
    if 'theta_ja' in lo and 'ambient_max' in lo:
        tj = float(lo['ambient_max']) + p_ic * float(lo['theta_ja'])
        s.row('IC junction temperature', round(tj, 1), 'C', f'<= {P["tj_max_c"]} C', tj <= P['tj_max_c'],
              f'theta_ja {lo["theta_ja"]} C/W: board-specific, check the datasheet test board')
    else:
        s.missing('IC junction temperature', 'losses.theta_ja and losses.ambient_max')


def render(name, s, policy_note):
    out = [f'# Converter worksheet: {name}', f'Policy: {policy_note}', '',
           '| Row | Value | Unit | Limit | Status | Note |', '|---|---|---|---|---|---|']
    for r in s.rows:
        v = '' if r['value'] is None else r['value']
        out.append(f"| {r['row']} | {v} | {r['unit']} | {r['limit'] or ''} | {r['status']} | {r['note']} |")
    c = {k: sum(r['status'] == k for r in s.rows) for k in ('PASS', 'FAIL', 'UNVERIFIED')}
    out += ['', f"converter_check: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED, {c['PASS']} PASS"]
    return '\n'.join(out), c


def main(argv=None):
    global P
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rail')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = tomllib.loads(Path(a.rail).read_text())
        P, pnote = load_policy(a.policy)
        s = Sheet()
        {'buck': buck, 'boost': boost, 'flyback': flyback}[d['topology']](d, s)
    except (KeyError, ValueError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'converter_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.rail).stem), s, pnote)
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
