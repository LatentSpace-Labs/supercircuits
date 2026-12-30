#!/usr/bin/env python3
"""interface_check.py - buses, board-to-board timing and connector contacts.

    python3 <plugin>/scripts/interface_check.py design/interfaces.toml [--policy design/policy.toml] [--json]

One file (template: templates/interfaces.toml) with any of:
  [[bus]]        RS-485 or CAN: termination count and load, fail-safe bias, rate x length, stubs
  [[sync_link]]  SPI-style read path: half a clock period against the round trip
  [[contact]]    connector contact current against its rating at temperature

Ratings and timing come from the parts' datasheets (MPN, revision) and are entered with their
source. A row that would pass on an unsourced or placeholder value is UNVERIFIED, never PASS.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced  # noqa: E402

C = 299792458.0
DEFAULTS = {  # also in templates/policy.toml [interfaces]
    'rs485_rate_length': 1e8,     # bps x m for 24 AWG twisted pair (TIA TSB-89 guideline); cable data overrides
    'rs485_failsafe_v': 0.2,      # idle differential needed by receivers without built-in fail-safe
    'rs485_min_load_ohm': 54,     # driver output is specified into this load
    'can_term_ohm': [50, 65],     # total CANH-CANL resistance with the bus off
    'timing_margin': 0.2,         # fraction of the half period left after the round trip
    'contact_current': 0.8,       # current <= this x the contact rating at temperature and pin count
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='interfaces', defaults=DEFAULTS)
KEYS = {
    '': 'name',
    'bus': 'name kind terminations unit_loads bias_ohm v_bias_min rate length stub stub_max',
    'sync_link': 'name f_clk length vf t_master_out t_slave_out t_master_setup t_buffers f_max_slave',
    'contact': 'name current contacts rating_at_temp sharing_allowed',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'share': 'sync_link.vf',
    'pulse': 'sync_link.t_master_out sync_link.t_slave_out sync_link.t_master_setup sync_link.t_buffers',
}


def par(*rs):
    rs = [float(r) for r in rs if r]
    return 1 / sum(1 / r for r in rs) if rs else float('inf')


def bus_rows(d, s):
    for b in d.get('bus', []):
        n, kind = b['name'], b['kind'].lower()
        first = len(s.rows)
        terms = b.get('terminations', [])
        if not terms:
            s.missing(f'{n}: termination', 'terminations = [ohm, ohm]: every termination on the bus, ours and others\'')
            continue
        rt = par(*terms)
        if kind == 'can':
            lo, hi = P['can_term_ohm']
            s.row(f'{n}: CANH-CANL resistance (bus off)', round(rt, 1), 'ohm', f'{lo} to {hi} ohm', lo <= rt <= hi,
                  f'{len(terms)} terminations; exactly two, at the trunk ends')
        else:
            rin = 12000 / float(b['unit_loads']) if b.get('unit_loads') else None
            rab = par(*terms, rin)
            rb = b.get('bias_ohm')
            load = par(rab, 2 * float(rb)) if rb else rab
            s.row(f'{n}: driver load', round(load, 1), 'ohm', f'>= {P["rs485_min_load_ohm"]} ohm', load >= P['rs485_min_load_ohm'],
                  f'{len(terms)} terminations, {b.get("unit_loads", 0)} unit loads (12 kohm per UL), bias {rb or "none"}')
            if 'unit_loads' not in b:
                s.unverify(first, 'unit_loads not given: the receivers are not in this load')
            if rb:
                v = float(b['v_bias_min']) * rab / (rab + 2 * float(rb))
                s.row(f'{n}: idle differential with bias', round(v * 1e3, 1), 'mV', f'>= {P["rs485_failsafe_v"] * 1e3:g} mV',
                      v >= P['rs485_failsafe_v'], 'bus idle, all drivers off, both ends terminated; one node biases the bus')
            if s.need(f'{n}: rate x length', b, ['rate', 'length']):
                rl = float(b['rate']) * float(b['length'])
                s.row(f'{n}: rate x length', f'{rl:.3g}', 'bps m', f'<= {P["rs485_rate_length"]:.3g}', rl <= P['rs485_rate_length'],
                      'guideline for 24 AWG twisted pair; cable attenuation and rise-time data override it')
        if 'stub' in b:
            first_s = len(s.rows)
            s.row(f'{n}: longest stub', float(b['stub']), 'm', f'<= {b["stub_max"]} m', float(b['stub']) <= float(b['stub_max']),
                  'stub limit for this bit rate from the physical-layer standard or transceiver data')
            if not sourced(b, 'stub_max_source'):
                s.unverify(first_s, 'stub_max_source not given')
        if not sourced(b, 'transceiver_source'):
            s.unverify(first, 'transceiver_source (unit load, drive, fail-safe from the datasheet) not given')


def sync_rows(d, s):
    for k in d.get('sync_link', []):
        n = k['name']
        first = len(s.rows)
        half = 0.5 / float(k['f_clk'])
        if 'vf' not in k:
            s.assume(f'{n}: velocity factor', 0.66, '', 'vf from the cable datasheet')
        tcable = float(k['length']) / (float(k.get('vf', 0.66)) * C)
        need = float(k['t_master_out']) + 2 * tcable + float(k['t_slave_out']) + float(k['t_master_setup']) + float(k.get('t_buffers', 0))
        left = half - need
        lim = P['timing_margin'] * half
        s.row(f'{n}: read path margin at {float(k["f_clk"]) / 1e6:g} MHz', round(left * 1e9, 2), 'ns', f'>= {lim * 1e9:.2f} ns ({P["timing_margin"]} x half period)',
              left >= lim, f'half period {half * 1e9:.1f} ns; round trip {need * 1e9:.1f} ns incl. cable {2 * tcable * 1e9:.2f} ns')
        if 'f_max_slave' in k:
            s.row(f'{n}: clock vs slave maximum', float(k['f_clk']) / 1e6, 'MHz', f'<= {float(k["f_max_slave"]) / 1e6:g} MHz',
                  float(k['f_clk']) <= float(k['f_max_slave']))
        if not sourced(k, 'master_source') or not sourced(k, 'slave_source'):
            s.unverify(first, 'master_source and slave_source (timing tables) needed')


def contact_rows(d, s):
    for c in d.get('contact', []):
        n = c['name']
        first = len(s.rows)
        i = float(c['current']) / int(c.get('contacts', 1))
        lim = P['contact_current'] * float(c['rating_at_temp'])
        s.row(f'{n}: current per contact', round(i, 2), 'A', f'<= {lim:g} A ({P["contact_current"]} x {c["rating_at_temp"]} A at temperature)',
              i <= lim, 'paralleled contacts do not share evenly: size each for the full current unless the maker says otherwise'
              if int(c.get('contacts', 1)) > 1 else 'rating from the derating curve at the ambient and number of loaded pins')
        if int(c.get('contacts', 1)) > 1 and not c.get('sharing_allowed', False):
            s.row(f'{n}: one contact carrying all current', float(c['current']), 'A', f'<= {lim:g} A',
                  float(c['current']) <= lim, 'set sharing_allowed only with the maker\'s statement')
        if not sourced(c, 'rating_source'):
            s.unverify(first, 'rating_source (derating curve, MPN, revision) not given')


def check(d):
    s = Sheet()
    bus_rows(d, s)
    sync_rows(d, s)
    contact_rows(d, s)
    if not s.rows:
        raise ValueError('no [[bus]], [[sync_link]] or [[contact]] entries')
    return s


def main(argv=None):
    return worksheet.run('interface_check', 'Interface worksheet', __doc__, KEYS, RANGES, P, load_policy, check, argv)


if __name__ == '__main__':
    sys.exit(main())
