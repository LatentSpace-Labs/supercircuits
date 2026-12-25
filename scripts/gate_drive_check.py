#!/usr/bin/env python3
"""gate_drive_check.py - worksheet for a gate drive and, optionally, a pulsed-current stage.

    python3 <plugin>/scripts/gate_drive_check.py design/drives/<stage>.toml [--policy design/policy.toml] [--json]

One stage file (template: templates/gate-drive.toml) with any of these tables: [device], [driver],
[gate], [switching], [bootstrap], [pulse], [load], [measure], [fault]. Rows are computed for the
tables that are present; a value a row needs but the file does not give makes it UNVERIFIED.
Device values must come from the part's datasheet: an estimate is entered as such in the
ledger and listed as an assumption, not typed here as a fact.

The gate-loop and Miller rows are first-order (series RLC, dv/dt x Cgd x R). They decide whether
a layout constraint or a part change is needed; they do not replace a simulation with the vendor
model or a Vgs measurement at the device pins (designing-gate-drive-and-pulsed-current).

[pulse] control says what sets the current, because that decides the rise time:
  "ballast"    a switch and a series resistor. The current settles at headroom / R_loop with tau = L / R_loop,
               so the 10-90 % rise is 2.2 L / R_loop, however high the bank voltage is.
  "regulated"  a current sink or other loop holds the current. Until it does, the full headroom drives the inductance.
A file that gives r_loop but no control is checked as "ballast", the slower of the two.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from converter_check import Sheet, render, rng  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [gate_drive]
    'vgs_overshoot_max_fraction': 1.0,   # peak Vgs <= this x abs max (1.0 = at the abs max line)
    'miller_max_fraction_vth': 0.5,      # induced Vgs on the off device <= this x Vth(min, hot)
    'bootstrap_drop_max': 0.5,           # V, if the stage file gives no bootstrap.v_drop_allowed
    'measure_bw_factor': 3.0,            # instrument bandwidth >= this x 0.35 / t_rise
    'rise_hand_fraction': 0.8,           # a rise estimate without the switch's own edge passes only below this x the limit
    'semiconductor_voltage': 0.8,        # from the derating profile when a policy is given
}
P = dict(DEFAULTS)


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    prof = data.get('project', {}).get('derating_profile', 'industrial')
    p['semiconductor_voltage'] = data.get('derating', {}).get(prof, {}).get('semiconductor_voltage', p['semiconductor_voltage'])
    p.update({k: v for k, v in data.get('gate_drive', {}).items() if k in DEFAULTS})
    return p, f'{path} (profile {prof})'


def overshoot(r, l, c):
    """Fractional overshoot of a series RLC step response; 0 when damped (zeta >= 1)."""
    zeta = (r / 2) * math.sqrt(c / l)
    return (math.exp(-math.pi * zeta / math.sqrt(1 - zeta ** 2)) if zeta < 1 else 0.0), zeta


def rise_time(l, r, headroom, i, control):
    """10-90 % current rise in a loop of inductance l and resistance r; None if the current never gets there."""
    if control == 'ballast':
        return math.log(9) * l / r
    if not r:
        return 0.8 * l * i / headroom
    end = headroom / r                                     # where the current would go if nothing held it at i
    return l / r * math.log((end - 0.1 * i) / (end - 0.9 * i)) if end > 0.9 * i else None


def rise_rows(p, i, v_hr, s):
    """Current rise time, and the inductance that still meets it."""
    lim, r = p.get('t_rise_max'), float(p.get('r_loop', 0))
    control = p.get('control', 'ballast' if r else None)
    if control not in ('ballast', 'regulated', None):
        raise ValueError(f'pulse.control = {control!r}: use "ballast" or "regulated"')
    lacks = [k for k, there in (('pulse.l_loop (estimate now, extracted after layout)', 'l_loop' in p), ('load.v_load and pulse.v_bank', v_hr is not None),
                                ('pulse.control ("ballast" or "regulated")', control), ('pulse.r_loop', r or control != 'ballast')) if not there]
    if lacks:
        if lim or 'l_loop' in p:
            s.missing('current rise time', ', '.join(lacks))
        return
    if v_hr <= 0:
        s.row('current rise time, 10-90 %', None, 'ns', 'bank above load voltage', False, 'no headroom: the current does not rise')
        return
    if control == 'ballast' and abs(v_hr / r / i - 1) > 0.1:    # then R_loop, or the control, is not what the file says
        s.row('current that the series resistance sets', round(v_hr / r, 1), 'A', f'{i:g} A +/-10 %', False if 'control' in p else None,
              'headroom / R loop: correct v_bank, v_load or r_loop' + ('' if 'control' in p else ', or give control = "regulated" if a loop holds the current'))
    how = '2.2 L / R loop' if control == 'ballast' else 'L with the full headroom, then held by the current loop, whose own delay is not in here'
    if 'control' not in p:
        how += '; control not given, taken as "ballast"'
    t_sw = float(p.get('t_switch', 0))
    tr = rise_time(float(p['l_loop']), r, v_hr, i, control)
    if tr is None:
        s.row('current rise time, 10-90 %', None, 'ns', f'headroom >= {0.9 * i * r:.1f} V', False, f'headroom {v_hr:.1f} V: the current never reaches 90 %')
        return
    tr = math.hypot(tr, t_sw)
    ok = (tr <= lim) if lim else None
    note = f'{how}; headroom {v_hr:.1f} V'
    if t_sw:
        note += f'; with {t_sw * 1e9:g} ns of switch edge, added in quadrature'
    elif ok and tr > P['rise_hand_fraction'] * lim:
        ok, note = None, note + f'; over {P["rise_hand_fraction"]:.0%} of the limit with an ideal switch: give pulse.t_switch, then simulate'
    else:
        note += '; ideal switch'
    s.row('current rise time, 10-90 %', round(tr * 1e9, 2), 'ns', f'<= {lim * 1e9:g} ns' if lim else None, ok, note)
    if lim:
        left = math.sqrt(max(0.0, lim ** 2 - t_sw ** 2))       # what the switch leaves for the loop; rise time is proportional to L
        s.row('loop inductance budget', round(left / rise_time(1.0, r, v_hr, i, control) * 1e9, 2), 'nH',
              note='whole loop incl. load and interconnect: write it as a layout constraint, then extract' + ('' if t_sw else '; upper bound, ideal switch'))


def need(s, row, table, keys):
    missing = [k for k in keys if k not in table]
    if missing:
        s.missing(row, ', '.join(missing))
    return not missing


def gate_rows(d, s):
    dev, drv, g = d.get('device', {}), d.get('driver', {}), d.get('gate', {})
    vmin, vmax = rng(drv['v_drive']) if 'v_drive' in drv else (None, None)
    # turn-on ringing at the gate
    if vmax is not None and need(s, 'Vgs peak at turn-on', {**dev, **g, **drv},
                                 ['vgs_abs_max', 'ciss', 'l_gate', 'rg_on', 'r_source']):
        r = float(g['rg_on']) + float(drv['r_source']) + float(dev.get('rg_int', 0))
        os_, z = overshoot(r, float(g['l_gate']), float(dev['ciss']))
        pk = vmax * (1 + os_)
        lim = P['vgs_overshoot_max_fraction'] * float(dev['vgs_abs_max'])
        s.row('Vgs peak at turn-on', round(pk, 2), 'V', f'<= {lim:g} V', pk <= lim,
              f'zeta {z:.2f}, overshoot {os_:.0%} on {vmax:g} V drive; first order, measure at the pins')
        if os_ > 0:
            r_crit = 2 * math.sqrt(float(g['l_gate']) / float(dev['ciss']))
            s.row('gate loop: R for zeta = 1', round(r_crit, 2), 'ohm', note='total series R that removes overshoot')
    # turn-off undershoot
    if vmax is not None and 'vgs_abs_min' in dev and all(k in g for k in ('l_gate', 'rg_off')) and 'ciss' in dev:
        r = float(g['rg_off']) + float(drv.get('r_sink', 0)) + float(dev.get('rg_int', 0))
        os_, z = overshoot(r, float(g['l_gate']), float(dev['ciss']))
        lo = -vmax * os_ + float(drv.get('v_off', 0))
        s.row('Vgs undershoot at turn-off', round(lo, 2), 'V', f'>= {dev["vgs_abs_min"]} V', lo >= float(dev['vgs_abs_min']),
              f'zeta {z:.2f}')
    # drive level and UVLO
    if vmin is not None and 'vgs_full' in dev:
        s.row('drive at minimum supply', vmin, 'V', f'>= {dev["vgs_full"]} V (Rds(on) spec)', vmin >= float(dev['vgs_full']))
    if ('uvlo_falling_min' in drv or 'supervisor_falling_min' in drv) and 'vgs_full' in dev:
        # an external supervisor that holds the driver inputs low counts as the cut-off when it is higher
        u = max(float(drv.get('uvlo_falling_min', 0)), float(drv.get('supervisor_falling_min', 0)))
        how = 'supervisor' if float(drv.get('supervisor_falling_min', 0)) >= float(drv.get('uvlo_falling_min', 0)) else 'driver UVLO'
        s.row('driver UVLO vs full enhancement', u, 'V', f'>= {dev["vgs_full"]} V', u >= float(dev['vgs_full']),
              f'cut-off by {how}; below this the FET runs half-on in its linear region')
    elif 'vgs_full' in dev and drv:
        s.missing('driver UVLO vs full enhancement', 'driver.uvlo_falling_min (datasheet minimum)')
    # Miller and common-source induced turn-on of the off device
    sw = d.get('switching', {})
    if 'dv_dt' in sw:
        if need(s, 'induced Vgs on the off device', {**dev, **g, **drv}, ['cgd', 'vth_min_hot', 'rg_off', 'r_sink']):
            r = float(g['rg_off']) + float(drv['r_sink']) + float(dev.get('rg_int', 0))
            v_m = float(sw['dv_dt']) * float(dev['cgd']) * r
            v_cs = float(g.get('l_cs', 0)) * float(sw.get('di_dt', 0))
            if 'l_cs' not in g and 'di_dt' in sw:
                s.missing('common-source inductance', 'gate.l_cs (shared source/sense path)')
            v = v_m + v_cs
            lim = P['miller_max_fraction_vth'] * float(dev['vth_min_hot'])
            s.row('induced Vgs on the off device', round(v, 3), 'V', f'<= {lim:g} V', v <= lim,
                  f'Miller {v_m:.2f} V + common-source {v_cs:.2f} V; upper bound, ignores the Cgs divider')
    # gate power
    if 'qg' in dev and 'fsw' in sw and vmax is not None:
        n = int(d.get('stage', {}).get('switches', 1))
        s.row('gate drive power', round(n * float(dev['qg']) * vmax * float(sw['fsw']), 3), 'W',
              note=f'{n} switch(es); most of it is dissipated in the driver and gate resistors')


def bootstrap_rows(d, s):
    b, dev, drv, sw = d.get('bootstrap'), d.get('device', {}), d.get('driver', {}), d.get('switching', {})
    if not b:
        return
    if not need(s, 'bootstrap droop', {**b, **dev, **sw}, ['c', 'qg', 't_on_max']):
        return
    if 'retention' not in b:
        s.missing('bootstrap droop', 'bootstrap.retention at the drive voltage (vendor DC-bias curve)')
        return
    c = float(b['c']) * float(b['retention'])
    q = float(dev['qg']) + float(b.get('i_load', 0)) * float(sw['t_on_max'])
    dv = q / c
    lim = float(b.get('v_drop_allowed', P['bootstrap_drop_max']))
    s.row('bootstrap droop', round(dv, 3), 'V', f'<= {lim:g} V', dv <= lim,
          f'Qg + i_load x t_on_max = {q * 1e9:.1f} nC on {c * 1e9:.0f} nF effective')
    if 'v_drive' in drv:
        vmin = rng(drv['v_drive'])[0]
        vb = vmin - float(b.get('vf', 0.7)) - dv
        for key, label in (('vgs_full', 'full enhancement'), ('uvlo_hb_falling_max', 'high-side UVLO')):
            src = dev if key == 'vgs_full' else drv
            if key in src:
                s.row(f'bootstrap minimum vs {label}', round(vb, 2), 'V', f'>= {src[key]} V', vb >= float(src[key]))
    if 't_off_min' in sw:
        s.row('bootstrap refresh current', round(q / float(sw['t_off_min']), 3), 'A',
              note='average diode current to refill in the minimum off-time; series R slows this')
    if b.get('t_on_unbounded'):
        s.row('100 % duty or unbounded on-time', 'yes', '', 'charge pump or max-duty limit', False,
              'a bootstrap cannot hold the gate indefinitely')


def deadtime_rows(d, s):
    sw, drv, dev, g = d.get('switching', {}), d.get('driver', {}), d.get('device', {}), d.get('gate', {})
    if 't_dead' not in sw:
        return
    t_off = dev.get('t_turnoff')
    note = 'device turn-off time from the datasheet at your Rg'
    if t_off is None and all(k in dev for k in ('ciss', 'vth_min_hot')) and 'rg_off' in g and 'v_drive' in drv:
        r = float(g['rg_off']) + float(drv.get('r_sink', 0)) + float(dev.get('rg_int', 0))
        t_off = r * float(dev['ciss']) * math.log(rng(drv['v_drive'])[1] / float(dev['vth_min_hot']))
        note = 'turn-off estimated as R x Ciss x ln(Vdrive / Vth); replace with the datasheet figure'
    if t_off is None or 'prop_mismatch_max' not in drv:
        s.missing('dead time', 'device.t_turnoff (or ciss, vth_min_hot, rg_off) and driver.prop_mismatch_max')
        return
    need_t = float(t_off) + float(drv['prop_mismatch_max'])
    s.row('dead time', float(sw['t_dead']) * 1e9, 'ns', f'>= {need_t * 1e9:.1f} ns', float(sw['t_dead']) >= need_t, note)
    if 'i_load' in sw and 'fsw' in sw:
        p = float(dev.get('vf_body', 0.8)) * float(sw['i_load']) * 2 * float(sw['t_dead']) * float(sw['fsw'])
        s.row('dead-time conduction loss', round(p, 3), 'W', note='body or reverse conduction; GaN reverse drop is several volts')


def pulse_rows(d, s):
    p, dev, ld = d.get('pulse'), d.get('device', {}), d.get('load', {})
    if not p:
        return
    i, tp, f = float(p['i_pulse']), float(p['t_pulse']), float(p['rep_rate'])
    q = i * tp
    duty = tp * f
    s.row('charge per pulse', round(q * 1e6, 2), 'uC', note=f'duty {duty:.3%}')
    v_hr = float(p['v_bank']) - float(ld['v_load']) if 'v_bank' in p and 'v_load' in ld else None
    if need(s, 'storage droop', p, ['v_bank', 'c_bank']):
        if 'c_retention' not in p:
            s.missing('storage droop', 'pulse.c_retention (ceramic DC-bias curve; 1.0 for film or electrolytic)')
        else:
            c = float(p['c_bank']) * float(p['c_retention'])
            dv = q / c
            vb = float(p['v_bank'])
            s.row('storage droop', round(dv, 3), 'V', note=f'{c * 1e6:.1f} uF effective; linear, upper bound for a constant-current pulse')
            if 'v_load' in ld:
                sag = float(p.get('i_droop_max', 0))           # what the flatness requirement lets the current fall
                v_need = float(ld['v_load']) + i * (1 - sag) * float(p.get('r_loop', 0))
                s.row('bank voltage at end of pulse', round(vb - dv, 2), 'V', f'>= {v_need:.2f} V (load + I x R loop)',
                      vb - dv >= v_need, f'current may fall {sag:.1%} in the pulse (i_droop_max)' if sag else
                      'below this the current falls inside the pulse; no fall allowed, as i_droop_max is not given: take it from the flatness requirement')
            else:
                s.missing('bank voltage at end of pulse', 'load.v_load at the pulse current')
            if 'r_charge' in p and 'v_supply' in p:
                tau = float(p['r_charge']) * c
                e = math.exp(-(1 / f - tp) / tau)
                v_start = float(p['v_supply']) - dv * e / (1 - e)
                s.row('bank voltage at start of pulse (steady state)', round(v_start, 2), 'V',
                      f'>= {vb:g} V - 1 %', v_start >= 0.99 * vb, f'recharge tau {tau * 1e3:.2f} ms vs period {1e3 / f:.2f} ms')
    if 'v_bank' in p and 'v_supply' in p:
        e_pulse = float(p['v_bank']) * q
        i_avg = e_pulse * f / float(p['v_supply']) / float(p.get('charger_eff', 0.85))
        if 'supply_i_avg_max' in p:
            s.row('supply average current', round(i_avg, 3), 'A', f'<= {p["supply_i_avg_max"]} A',
                  i_avg <= float(p['supply_i_avg_max']), 'energy per pulse x rate / charger efficiency')
    rise_rows(p, i, v_hr, s)
    # turn-off energy
    if 'l_loop' in p:
        e = 0.5 * float(p['l_loop']) * i ** 2
        clamp = p.get('clamp')
        ok = bool(clamp) or bool(dev.get('avalanche_rated'))
        s.row('loop energy at turn-off', round(e * 1e6, 3), 'uJ', 'clamp or avalanche rating', ok,
              f'clamp: {clamp}' if clamp else 'no clamp named; GaN has no avalanche rating')
    # device pulse rating at this width, load ratings
    if 'i_pulse_rated' in dev:
        s.row('switch pulse current vs SOA at this width', i, 'A', f'<= {dev["i_pulse_rated"]} A', i <= float(dev['i_pulse_rated']),
              'read from the SOA curve at t_pulse and Vds, at hot case temperature')
    else:
        s.missing('switch pulse current vs SOA', f'device.i_pulse_rated (SOA at {tp * 1e6:g} us and hot case)')
    for key, val, unit, label in (('max_pulse_width', tp, 's', 'load pulse width'), ('max_duty', duty, '', 'load duty')):
        if key in ld:
            s.row(f'{label} vs its rating', val, unit, f'<= {ld[key]}', val <= float(ld[key]))
        else:
            s.missing(f'{label} vs its rating', f'load.{key} from the load datasheet')
    if 'vds_rated' in dev and 'v_bank' in p:
        vpk = float(p.get('v_peak_drain', p['v_bank']))
        lim = P['semiconductor_voltage'] * float(dev['vds_rated'])
        s.row('drain voltage peak vs derated rating', vpk, 'V', f'<= {lim:g} V', vpk <= lim,
              'v_peak_drain from the clamp design or a measurement; v_bank alone ignores ringing'
              if 'v_peak_drain' not in p else '')


def fault_rows(d, s):
    p, fl, dev = d.get('pulse'), d.get('fault', {}), d.get('device', {})
    if not p:
        return
    if 'r_loop' in p and 'v_bank' in p:
        i_sc = float(p['v_bank']) / max(float(p['r_loop']), 1e-6)
        if 'i_pulse_rated' in dev:
            s.row('shorted-load current', round(i_sc, 1), 'A', f'<= {dev["i_pulse_rated"]} A for the hardware on-time limit',
                  i_sc <= float(dev['i_pulse_rated']), 'v_bank / r_loop; load shorted')
        else:
            s.row('shorted-load current', round(i_sc, 1), 'A', note='compare with the switch SOA at the hardware on-time limit')
    if not fl.get('hw_on_time_limit'):
        s.missing('hardware on-time limit', 'fault.hw_on_time_limit = "<how>" (a stuck trigger or firmware fault must not hold the switch on)')


def measure_rows(d, s):
    p, m = d.get('pulse', {}), d.get('measure')
    tr = p.get('t_rise_max') or d.get('switching', {}).get('t_edge')
    if not tr:
        return
    need_bw = P['measure_bw_factor'] * 0.35 / float(tr)
    if not m:
        s.missing('measurement bandwidth', f'a [measure] table (scope_bw, probe_bw, current_bw); need >= {need_bw / 1e6:.0f} MHz each')
        return
    for k in ('scope_bw', 'probe_bw', 'current_bw'):
        if k in m:
            s.row(f'{k.replace("_bw", "")} bandwidth', round(float(m[k]) / 1e6, 1), 'MHz', f'>= {need_bw / 1e6:.0f} MHz',
                  float(m[k]) >= need_bw)
        else:
            s.missing(f'{k.replace("_bw", "")} bandwidth', f'measure.{k}')


def main(argv=None):
    global P
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('stage')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = tomllib.loads(Path(a.stage).read_text())
        P, pnote = load_policy(a.policy)
        s = Sheet()
        if d.get('driver') or d.get('gate'):
            gate_rows(d, s)
        bootstrap_rows(d, s)
        deadtime_rows(d, s)
        pulse_rows(d, s)
        fault_rows(d, s)
        measure_rows(d, s)
        if not s.rows:
            raise ValueError('no [driver], [gate], [bootstrap], [switching] or [pulse] table')
    except (KeyError, ValueError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'gate_drive_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.stage).stem), s, pnote)
    text = text.replace('# Converter worksheet:', '# Gate drive worksheet:').replace('converter_check:', 'gate_drive_check:')
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
