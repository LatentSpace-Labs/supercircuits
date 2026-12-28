#!/usr/bin/env python3
"""protection_check.py - input and port protection against stated surge, transient and ESD threats.

    python3 <plugin>/scripts/protection_check.py design/protection.toml [--policy design/policy.toml] [--json]

One file (template: templates/protection.toml) with:
  [line]              continuous maximum, reverse connection, what must survive it
  [[threat]]          each test pulse: open-circuit voltage, source impedance, waveform, polarity,
                      and the standard clause it comes from
  [[clamp]]           each TVS or varistor: standoff, breakdown, clamp point, pulse rating per waveform
  [[downstream]]      each part a clamp protects, with its absolute maximum
  [[linear_clamp]]    an active surge stopper or FET clamp for long, energy-rich surges
  [[fuse]]            melting I2t against the pulses it passes
  [[esd]]             a port line: TVS capacitance and clamp at the IEC 61000-4-2 30 ns current

Threat levels, clamp ratings and absolute maxima are NOT built in: each is entered with its source.
A row that would pass on an unsourced or placeholder value is UNVERIFIED, never PASS.

Model: the clamp is a straight line V = Vbr_max + Rd * I with Rd from its datasheet clamp point,
driven by a Thevenin source (Voc, Zs). During a negative pulse the reverse blocker sees the pulse plus what the
input capacitors still hold: [line] v_held, by default v_max; 0 only if there are none. It ignores wiring inductance and the bulk capacitor, which
both share the pulse in a real board, so treat results as sizing; the surge test is the evidence.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced  # noqa: E402

# Integral of (i/Ipk)^2 dt for the standard current shapes, in seconds.
#  8/20 (IEC 61000-4-5 form i ~ t^3 exp(-t/tau), tau = 3.911 us): 3.113 tau = 12.17 us
#  10/1000 (exponential tail, tau = 1000 us / ln 2): tau / 2 = 721 us
I2T_WIDTH = {'8/20': 12.17e-6, '10/1000': 721.3e-6}

DEFAULTS = {  # also in templates/policy.toml [protection]
    'abs_max_fraction': 0.9,      # clamp voltage <= this x the protected part's absolute maximum
    'pulse_current_fraction': 0.8,  # peak clamp current <= this x its rated Ipp at the same waveform
    'fuse_pulse_fraction': 0.3,   # pulse I2t <= this x melting I2t (fuse maker's pulse-cycle curve)
    'esd_a_per_kv': 2.0,          # IEC 61000-4-2 contact current at 30 ns, per kV of test level
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='protection', defaults=DEFAULTS)
KEYS = {
    '': 'name',
    'line': 'v_max v_reverse v_held reverse_no_current blocker_vds',
    'threat': 'name waveform v_oc z_source polarity pulses_per_polarity duration_s clamps',
    'clamp': 'ref position unidirectional v_rwm v_br_min v_br_max v_c i_c energy_j protects',
    'clamp.ipp': None,                  # rated peak pulse current, one key per waveform
    'downstream': 'name v_abs_max',
    'fuse': 'ref threat i2t_melt',
    'linear_clamp': 'name threat i_load v_clamp soa_w',
    'esd': 'name level_kv c_line_pf c_budget_pf i_tlp v_clamp_tlp pin_max_v',
}
RANGES = {}     # every number has to be 0 or more: the direction of a voltage is in polarity and in the key's name


def solve(c, t):
    """(peak clamp current, clamp voltage) for clamp c driven by threat t's Thevenin source."""
    vbr = float(c['v_br_max'])
    rd = (float(c['v_c']) - vbr) / float(c['i_c'])
    voc, zs = float(t['v_oc']), float(t['z_source'])
    if voc <= float(c['v_br_min']):
        return 0.0, voc
    i = max(0.0, (voc - vbr) / (zs + rd))
    return i, vbr + rd * i


def line_rows(d, s):
    ln = d.get('line', {})
    for c in d.get('clamp', []):
        if s.need(f'{c["ref"]}: standoff vs line maximum', ln, ['v_max']):
            first = len(s.rows)
            s.row(f'{c["ref"]}: standoff vs line maximum', float(c['v_rwm']), 'V', f'>= {ln["v_max"]} V',
                  float(c['v_rwm']) >= float(ln['v_max']), 'below this the clamp leaks or conducts in normal operation')
            if not sourced(c, 'rating_source'):
                s.unverify(first, f'{c["ref"]} rating_source not given')
    if 'v_reverse' in ln:
        before = [c for c in d.get('clamp', []) if c.get('position') == 'before_reverse_block']
        for c in before:
            if c.get('unidirectional', True) and ln.get('reverse_no_current', False):
                s.row(f'{c["ref"]}: reverse connection', -float(ln['v_reverse']), 'V', 'no forward conduction', False,
                      'a unidirectional clamp ahead of the reverse blocker conducts forward and opens the fuse')
        if 'blocker_vds' in ln:
            first = len(s.rows)
            s.row('reverse blocker vs reverse connection', float(ln['blocker_vds']), 'V', f'>= {ln["v_reverse"]} V',
                  float(ln['blocker_vds']) >= float(ln['v_reverse']))
            if not sourced(ln, 'blocker_vds_source'):
                s.unverify(first, 'blocker_vds_source (MPN + datasheet) not given')


def threat_rows(d, s):
    clamps = {c['ref']: c for c in d.get('clamp', [])}
    down = {x['name']: x for x in d.get('downstream', [])}
    ln = d.get('line', {})
    for t in d.get('threat', []):
        tname = t['name']
        first_t = len(s.rows)
        pol = t.get('polarity', 'both')
        for ref in t.get('clamps', []):
            c = clamps[ref]
            first = len(s.rows)
            i, vc = solve(c, t)
            wave = t['waveform']
            ipp = c.get('ipp', {}).get(wave)
            if i == 0:
                s.row(f'{tname} -> {ref}: does not conduct', float(t['v_oc']), 'V', note=f'Voc below Vbr min {c["v_br_min"]} V')
            elif wave == 'rect':
                e = vc * i * float(t['duration_s'])
                if 'energy_j' in c:
                    s.row(f'{tname} -> {ref}: energy', round(e, 3), 'J', f'<= {c["energy_j"]} J', e <= float(c['energy_j']),
                          f'{i:.1f} A for {t["duration_s"]} s at {vc:.1f} V; a long surge usually needs an active clamp')
                else:
                    s.row(f'{tname} -> {ref}: energy', round(e, 3), 'J', 'clamp energy rating at this duration', None,
                          'needs energy_j for this pulse length from the datasheet')
            elif ipp is None:
                s.row(f'{tname} -> {ref}: peak current', round(i, 1), 'A', f'rated Ipp at {wave}', None,
                      f'no {wave} rating entered; read the datasheet curve, do not scale another waveform by rule of thumb')
            else:
                lim = P['pulse_current_fraction'] * float(ipp)
                s.row(f'{tname} -> {ref}: peak current', round(i, 1), 'A', f'<= {lim:g} A ({P["pulse_current_fraction"]} x {ipp} A {wave})',
                      i <= lim, f'Zs {t["z_source"]} ohm, Rd {(float(c["v_c"]) - float(c["v_br_max"])) / float(c["i_c"]):.3f} ohm')
            if not c.get('protects') and i > 0:
                s.missing(f'{tname} -> {ref}: clamp voltage at what it protects', f'clamp.protects = ["<name of a [[downstream]] entry>"] ({vc:.1f} V here)')
            for name in c.get('protects', []):
                x = down[name]
                lim = P['abs_max_fraction'] * float(x['v_abs_max'])
                f2 = len(s.rows)
                s.row(f'{tname} -> {ref} clamp at {name}', round(vc, 1), 'V', f'<= {lim:g} V ({P["abs_max_fraction"]} x abs max {x["v_abs_max"]} V)',
                      vc <= lim, 'linear clamp model; real clamp rises faster above rated Ipp, and trace inductance adds L di/dt')
                if not sourced(x, 'v_abs_max_source'):
                    s.unverify(f2, f'{name} v_abs_max_source not given')
            if not sourced(c, 'rating_source'):
                s.unverify(first, f'{ref} rating_source (MPN + datasheet revision) not given')
            for fz in d.get('fuse', []):
                width = I2T_WIDTH.get(wave) or (float(t['duration_s']) if wave == 'rect' else None)
                if fz.get('threat') == tname and i > 0 and width:
                    i2t = i ** 2 * width * int(t.get('pulses_per_polarity', 1))
                    lim = P['fuse_pulse_fraction'] * float(fz['i2t_melt'])
                    f3 = len(s.rows)
                    s.row(f'{fz["ref"]}: pulse I2t ({tname})', round(i2t, 3), 'A2s', f'<= {lim:g} A2s ({P["fuse_pulse_fraction"]} x melting)',
                          i2t <= lim, 'summed over the pulses of one polarity; the clamp current also flows through the fuse')
                    if wave != 'rect' and 'pulses_per_polarity' not in t:
                        s.unverify(f3, 'threat.pulses_per_polarity not given: one pulse taken')
                    if not sourced(fz, 'i2t_melt_source'):
                        s.unverify(f3, f'{fz["ref"]} i2t_melt_source not given')
        if pol in ('neg', 'both') and 'blocker_vds' in ln:
            before = [clamps[r] for r in t.get('clamps', []) if clamps[r].get('position') == 'before_reverse_block']
            if not before:
                v_seen, why = float(t['v_oc']), 'no clamp ahead of the blocker: it turns off and sees the open-circuit voltage'
            elif all(c.get('unidirectional', True) for c in before):
                v_seen, why = 1.0, 'unidirectional clamp ahead conducts forward (about 1 V)'
            else:
                v_seen = min(solve(c, t)[1] for c in before if not c.get('unidirectional', True))
                why = 'bidirectional clamp ahead sets the negative peak'
            untold = [c['ref'] for c in before if 'unidirectional' not in c]
            first = len(s.rows)
            held = float(ln.get('v_held', ln['v_max']))
            if held:
                why += f'; plus {held:g} V still held by the capacitors behind the blocker'
            s.row(f'{tname} (negative) at reverse blocker', round(v_seen + held, 1), 'V', f'<= {ln["blocker_vds"]} V',
                  v_seen + held <= float(ln['blocker_vds']), why)
            if untold:
                s.unverify(first, f'unidirectional = true or false not given for {", ".join(untold)}')
            if not sourced(ln, 'blocker_vds_source'):
                s.unverify(first, 'blocker_vds_source (MPN + datasheet) not given')
        if not sourced(t, 'level_source'):
            s.unverify(first_t, 'threat level_source (standard, edition, clause) not given')


def linear_rows(d, s):
    threats = {t['name']: t for t in d.get('threat', [])}
    for lc in d.get('linear_clamp', []):
        t = threats[lc['threat']]
        if not s.need(f'{lc["name"]}: FET power during {t["name"]}', t, ['duration_s']):
            continue
        first = len(s.rows)
        il = float(lc['i_load'])
        vnode = float(t['v_oc']) - il * float(t['z_source'])
        p = max(0.0, (vnode - float(lc['v_clamp'])) * il)
        dur = float(t['duration_s'])
        s.row(f'{lc["name"]}: FET power during {t["name"]}', round(p, 1), 'W', f'<= {lc["soa_w"]} W (SOA at {dur} s, hot case)',
              p <= float(lc['soa_w']), f'node {vnode:.1f} V clamped to {lc["v_clamp"]} V at {il} A; energy {p * dur:.2f} J')
        if not sourced(lc, 'soa_w_source'):
            s.unverify(first, 'soa_w_source (SOA curve at this pulse width and case temperature) not given')
        if not sourced(t, 'level_source'):
            s.unverify(first, 'threat level_source not given')


def esd_rows(d, s):
    for e in d.get('esd', []):
        first = len(s.rows)
        n = e['name']
        cap = ['c_line_pf', 'c_budget_pf']
        if any(k in e for k in cap) and s.need(f'{n}: clamp capacitance', e, cap):
            s.row(f'{n}: clamp capacitance', float(e['c_line_pf']), 'pF', f'<= {e["c_budget_pf"]} pF',
                  float(e['c_line_pf']) <= float(e['c_budget_pf']), 'budget from the interface (eye, edge rate)')
        need = P['esd_a_per_kv'] * float(e['level_kv'])
        if float(e.get('i_tlp', 0)) < need:
            s.row(f'{n}: clamp at test current', float(e.get('v_clamp_tlp', 0)) or None, 'V', f'TLP point at >= {need:g} A', None,
                  f'datasheet clamp given at {e.get("i_tlp", "?")} A; the {e["level_kv"]} kV test drives about {need:g} A at 30 ns')
        else:
            lim = float(e['pin_max_v'])
            s.row(f'{n}: clamp at {e["i_tlp"]} A TLP', float(e['v_clamp_tlp']), 'V', f'<= {lim:g} V at the protected pin',
                  float(e['v_clamp_tlp']) <= lim, 'the protected IC must also survive the residual current; series R helps')
        if not sourced(e, 'rating_source'):
            s.unverify(first, 'rating_source (MPN + datasheet revision) not given')
        if not sourced(e, 'pin_max_v_source'):
            s.unverify(first, 'pin_max_v_source not given')


def check(d):
    s = Sheet()
    line_rows(d, s)
    threat_rows(d, s)
    linear_rows(d, s)
    esd_rows(d, s)
    if not s.rows:
        raise ValueError('no [line], [[threat]], [[linear_clamp]] or [[esd]] entries')
    return s


def main(argv=None):
    return worksheet.run('protection_check', 'Protection worksheet', __doc__, KEYS, RANGES, P, load_policy, check, argv)


if __name__ == '__main__':
    sys.exit(main())
