#!/usr/bin/env python3
"""operation_check.py - is the described behaviour complete, and do its numbers work?

    python3 <plugin>/scripts/operation_check.py design/operation.toml [--policy design/policy.toml] [--json]
    python3 <plugin>/scripts/operation_check.py design/operation.toml --write design/operation.md

One file (template: templates/operation.toml):
  [[output]]    every output, its safe level and its level at reset; hazard = true if it can hurt or destroy
  [[state]]     level of every output in every state; one is initial = true
  [[event]]     everything that can happen; by = "person" | "host" | "board"
  [[question]]  what nobody has decided: question, built (what is built until then), who
  [[on]]        state(s) + event -> to; [[ignore]] state(s) + event + why; either may have a
                guard, and then one entry with guard = "otherwise" covers the rest
  [[reaction]]  time from a cause to the safe output, as terms that add up, against its limit
  [[setting]]   range, start value, limit from the hardware, how often it is written
  [[constant]]  every other number the firmware needs: value, unit, why, source
  [storage]     endurance of the memory the settings live in
  [bus]         character size, nodes, cycle; [[poll]] what the host reads and writes
  [[register]]  address, access, type, scale, range or enum; [host_loss] what happens when the host is silent

Checked: every state answers every event once; every state can be reached and left; no hazardous output at
reset, in the initial state, or after an event that nobody commanded; reaction times; ranges against hardware
limits; memory wear; registers against their type and setting; bus time per cycle.
--write puts the tables into the text between the lines <!-- operation:begin --> and <!-- operation:end -->.

An entry with open = "question" or a source that is missing or a placeholder never passes: it is UNVERIFIED.
Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [operation]
    'reaction_fraction': 0.8,      # worst-case reaction <= this x the limit
    'bus_load': 0.8,               # bus time used <= this x the cycle
    'memory_wear': 0.5,            # writes over the product's life <= this x rated endurance
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='operation', defaults=DEFAULTS)
KEYS = {
    '': 'name',
    'output': 'name hazard safe at_reset open built who',
    'state': 'name initial final kind shows open built who',
    'state.outputs': None,              # one key per output
    'event': 'name by when stop open built who',
    'on': 'state event guard to action accepted_by open built who',
    'ignore': 'state event guard open built who',
    'reaction': 'name limit_ms open built who',
    'reaction.terms': 'what ms period_ms readings',
    'constant': 'name value unit open built who',
    'setting': 'name min max default unit band hard_min hard_max required_min required_max safety stored when_wrong write_every_s writes_per_day '
               'open built who',
    'setting.enum': None,
    'storage': 'records_per_page pages erase_cycles life_years power_loss open built who',
    'bus': 'protocol baud bits_per_char nodes cycle_ms answer_ms host_gap_ms silence_chars open built who',
    'poll': 'name kind first count every_ms tx_bytes rx_bytes',
    'host_loss': 'after_ms action open built who',
    'register': 'address name access type words scale unit min max setting states meaning when_wrong open built who',
    'register.enum': None,
    'register.bits': None,
    'question': 'about question built who',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'any': 'constant.value setting.min setting.max setting.default setting.hard_min setting.hard_max setting.required_min '
           'setting.required_max setting.enum.* register.min register.max register.scale register.enum.*',
}
TYPES = {'u8': (0, 255), 'i8': (-128, 127), 'u16': (0, 65535), 'i16': (-32768, 32767),
         'u32': (0, 2**32 - 1), 'i32': (-2**31, 2**31 - 1), 'f32': (-3.4e38, 3.4e38)}
WORDS = {'u32': 2, 'i32': 2, 'f32': 2}
BEGIN, END = '<!-- operation:begin -->', '<!-- operation:end -->'
YEAR_S = 365.25 * 86400


def many(v):
    return v if isinstance(v, list) else [v]


def states_of(entry, names):
    out = []
    for n in many(entry['state']):
        if n == '*':
            out += names
        elif n not in names:
            raise ValueError(f'unknown state {n!r}')
        else:
            out.append(n)
    return out


def matrix(d):
    """(state, event) -> list of entries. '*' gives way to an entry that names the state."""
    names = [s['name'] for s in d['state']]
    events = {e['name'] for e in d['event']}
    m = {}
    for kind in ('on', 'ignore'):
        for x in d.get(kind, []):
            for ev in many(x['event']):
                if ev not in events:
                    raise ValueError(f'unknown event {ev!r}')
                for st in states_of(x, names):
                    m.setdefault((st, ev), []).append((many(x['state']) == ['*'], kind, x))
    for k, v in m.items():
        named = [e for e in v if not e[0]]
        m[k] = [(kind, x) for _, kind, x in (named or v)]
    return m


def dangerous(state, d):
    return [o['name'] for o in d.get('output', []) if o.get('hazard')
            and str(state.get('outputs', {}).get(o['name'], '?')) != str(o['safe'])]


def verdict(problems, unknown=()):
    if problems:
        return False, '; '.join(problems)
    if unknown:
        return None, '; '.join(unknown)
    return True, ''


def behaviour_rows(d, s):
    if 'state' not in d:
        s.missing('states', '[[output]], [[state]], [[event]] and [[on]]')
        return
    states = {x['name']: x for x in d['state']}
    events = {x['name']: x for x in d.get('event', [])}
    m = matrix(d)
    outs = d.get('output', [])

    bad = [f'{o["name"]} is {o.get("at_reset", "not given")} at reset, safe is {o["safe"]}' for o in outs
           if o.get('hazard') and str(o.get('at_reset')) != str(o['safe'])]
    ok, note = verdict(bad, [f'{o["name"]}: reset level needs a source' for o in outs if not sourced(o)])
    s.row('outputs safe at reset and without firmware', len(outs), 'outputs', 'hazardous ones safe', ok, note)
    if not any(o.get('hazard') for o in outs):
        s.row('hazardous outputs', 0, '', note='none marked hazard = true: say so in the text, with why')

    gaps = [f'{n}: {o["name"]}' for n, st in states.items() for o in outs if o['name'] not in st.get('outputs', {})]
    s.row('every output defined in every state', len(gaps), 'gaps', '0', *verdict(gaps))

    initial = [n for n, st in states.items() if st.get('initial')]
    if len(initial) != 1:
        s.row('one initial state', len(initial), '', '1', False, 'where does power-up, and every reset, end?')
        return
    hot = dangerous(states[initial[0]], d)
    s.row('initial state is safe', initial[0], '', 'no hazardous output', not hot, ', '.join(hot))

    gaps = [f'{st} + {ev}' for st in states for ev in events if (st, ev) not in m]
    s.row('every state answers every event', len(gaps), 'gaps', '0', *verdict(gaps))
    # guarded answers need exactly one that covers the rest: no guard, or guard = "otherwise"
    twice = [f'{st} + {ev}' + ('' if n else ': what if no guard is true?') for (st, ev), v in m.items()
             if (n := sum(x.get('guard', 'otherwise') == 'otherwise' for _, x in v)) != 1]
    s.row('one answer each', len(twice), 'conflicts', '0', *verdict(twice))
    nowhy = [f'{x["state"]} + {x["event"]}' for x in d.get('ignore', []) if not str(x.get('why', '')).strip()]
    if nowhy:
        s.row('ignored events have a reason', len(nowhy), 'missing', '0', *verdict(nowhy))
    lost = [x['to'] for x in d.get('on', []) if x['to'] not in states]
    if lost:
        raise ValueError(f'unknown target state(s): {lost}')

    edges = {(st, x['to']) for (st, _), v in m.items() for k, x in v if k == 'on' and x['to'] != st}
    seen, todo = set(initial), list(initial)
    while todo:
        here = todo.pop()
        for a, b in edges:
            if a == here and b not in seen:
                seen.add(b)
                todo.append(b)
    s.row('every state can be reached', len(states) - len(seen), 'unreachable', '0', *verdict(sorted(set(states) - seen)))
    stuck = [n for n, st in states.items() if not any(a == n for a, _ in edges) and not st.get('final')]
    s.row('every state can be left', len(stuck), 'stuck', '0', *verdict(stuck))

    if any(o.get('hazard') for o in outs):
        danger = [n for n in states if dangerous(states[n], d)]
        level = {o['name']: (o['safe'], o.get('hazard')) for o in outs}
        s.row('states with a hazardous output on', len(danger), '', note='; '.join(
            f'{n}: ' + ', '.join(f'{o} = "{states[n]["outputs"].get(o)}", safe is "{level[o][0]}"' for o in dangerous(states[n], d)) for n in danger))
        stops = {n for n, e in events.items() if e.get('stop')}
        if not stops:
            s.row('stop', None, '', 'an event with stop = true', False, 'nothing is marked as the way to stop the hazard')
        ways = [f'{n} + {ev} -> {x["to"]}' for n in states for ev in stops for k, x in m.get((n, ev), [])
                if k == 'on' and dangerous(states[x['to']], d)]
        armed = [st for (st, ev), v in m.items() for k, x in v if k == 'on' and st not in danger and x['to'] in danger
                 and events[ev].get('by', 'board') == 'board']      # off now, but it will start by itself
        ways += [f'{n} has no answer to {ev}' for n in danger + sorted(set(armed)) for ev in stops if (n, ev) not in m]
        ways += [f'{n} ignores {ev}' for n in danger + sorted(set(armed)) for ev in stops for k, x in m.get((n, ev), []) if k == 'ignore']
        s.row('stop works wherever a hazard is on or can start by itself', len(ways), 'failures', '0', *verdict(ways))
        def why(n):
            return ' (' + ', '.join(f'{o} = "{states[n]["outputs"].get(o)}", safe is "{level[o][0]}"' for o in dangerous(states[n], d)) + ')'
        for n in danger:      # a state that starts the hazard, entered without a command
            for (st, ev), v in sorted(m.items()):
                for k, x in v:
                    if k != 'on' or x['to'] != n or dangerous(states[st], d):
                        continue
                    if events[ev].get('by', 'board') == 'board':
                        who = x.get('accepted_by', '')
                        s.row(f'{st} + {ev} -> {n}', 'starts by itself', '', 'a person or the host starts it',
                              True if sourced(x, 'accepted_by') else (None if x.get('open') else False),
                              f'accepted by {who}' if who else x.get('open', 'the hazard starts with nobody asking for it; accepted_by = "<person, date>" if wanted') + why(n))
                    waiting = states[st].get('kind') == 'fault' and not x.get('guard')
                    if waiting:
                        s.row(f'{st} + {ev} -> {n}', 'fault straight to hazard', '', 'via a safe state', False,
                              'clearing a fault and starting are two actions, or give the guard that proves the cause is gone')


def questions(d):
    """Every open point: where, question, what is built until then, who answers."""
    out = [(x.get('about', 'general'), x['question'], x.get('built', ''), x.get('who', '')) for x in d.get('question', [])]
    for kind in ('output', 'state', 'event', 'on', 'ignore', 'setting', 'register', 'reaction', 'constant'):
        for x in d.get(kind, []):
            if x.get('open'):
                where = x.get('name') or ' / '.join(many(x['state'])) + ' + ' + ' / '.join(many(x['event']))
                out.append((where, x['open'], x.get('built', ''), x.get('who', '')))
    names = {'storage': 'stored values', 'bus': 'link to the host', 'host_loss': 'silent host'}
    return out + [(names[k], d[k]['open'], d[k].get('built', ''), d[k].get('who', '')) for k in ('storage', 'bus', 'host_loss') if d.get(k, {}).get('open')]


def constant_rows(d, s):
    for c in d.get('constant', []):
        s.row(f'constant: {c["name"]}', c['value'], c.get('unit', ''), 'has a source', True if sourced(c) else None, c.get('why', ''))


def question_rows(d, s):
    for where, q, built, who in questions(d):
        s.row(f'open: {where}', None, '', 'answered', None, q + (f'; until then: {built}' if built else '; what is built until then?') + (f'; {who}' if who else '; who answers?'))


def reaction_time(r):
    total, parts, unknown = 0.0, [], []
    for t in r['terms']:
        if 'ms' in t:
            v = float(t['ms'])
        else:                                   # n equal readings: the change can fall just after one
            v = float(t['period_ms']) * int(t.get('readings', 1))
        total += v
        parts.append(f'{t["what"]} {v:g}')
        if not sourced(t):
            unknown.append(t['what'])
    return total, ' + '.join(parts), unknown


def reaction_rows(d, s):
    hazards = [o['name'] for o in d.get('output', []) if o.get('hazard')]
    if hazards and not d.get('reaction'):
        s.missing('reaction times', '[[reaction]] for each cause that must make a hazardous output safe')
    for r in d.get('reaction', []):
        total, parts, unknown = reaction_time(r)
        limit = float(r['limit_ms']) * P['reaction_fraction']
        ok = total <= limit
        if ok and (unknown or not sourced(r, 'limit_source')):
            ok = None
            parts += f' (no source: {", ".join(unknown) or "limit"})'
        s.row(f'reaction: {r["name"]}', round(total, 1), 'ms', f'<= {limit:g} ms ({P["reaction_fraction"]} x {r["limit_ms"]:g})', ok, parts)


def setting_rows(d, s):
    worn = 0.0
    for x in d.get('setting', []):
        n = x['name']
        if 'enum' in x:
            s.row(f'{n}: start value', x['default'], '', 'one of the choices', x['default'] in x['enum'].values() or x['default'] in x['enum'])
        else:
            lo, hi, df = float(x['min']), float(x['max']), float(x['default'])
            s.row(f'{n}: start value in range', df, x.get('unit', ''), f'{lo:g} to {hi:g}', lo <= df <= hi)
            band = float(x.get('band', 0))
            for key, good in (('hard_max', lambda v: hi + band <= v), ('hard_min', lambda v: lo - band >= v)):
                if key in x:
                    ok = good(float(x[key]))
                    s.row(f'{n}: range inside {key}', hi if key == 'hard_max' else lo, x.get('unit', ''), f'{x[key]:g}',
                          (True if sourced(x, 'hard_source') else None) if ok else False,
                          x.get('hard_source', 'hard_source not given') + (f'; with {band:g} for the control around it' if band else ''))
            for key, good in (('required_max', lambda v: hi >= v), ('required_min', lambda v: lo <= v)):
                if key in x:
                    s.row(f'{n}: range covers {key}', hi if key == 'required_max' else lo, x.get('unit', ''), f'{x[key]:g}', True if good(float(x[key])) else (None if x.get('open') else False),
                          '' if good(float(x[key])) else 'less than the requirement asks: the requirement or the hardware has to change, a person decides')
            if x.get('safety') and not ('hard_max' in x or 'hard_min' in x):
                s.missing(f'{n}: limit', 'hard_max or hard_min: the value beyond which the hardware or a requirement is broken')
        if not str(x.get('when_wrong', '')).strip():
            s.missing(f'{n}: value outside the range', 'when_wrong: what is done with a wrong value, received or read from memory')
        if x.get('stored', True):
            if 'write_every_s' in x:
                worn += YEAR_S / float(x['write_every_s'])
            elif 'writes_per_day' in x:
                worn += float(x['writes_per_day']) * 365.25
            else:
                s.missing(f'{n}: how often it is stored', 'write_every_s or writes_per_day at the worst case, not at the usual one')
    st = d.get('storage')
    if st:
        cap = float(st['records_per_page']) * float(st['pages']) * float(st['erase_cycles'])
        use = worn * float(st['life_years'])
        lim = cap * P['memory_wear']
        ok = use <= lim
        s.row('memory writes over the life', f'{use:.3g}', '', f'<= {lim:.3g} ({P["memory_wear"]} x {cap:.3g})',
              (True if sourced(st) else None) if ok else False,
              f'worn out after {cap / worn:.2g} years at this rate' if worn else 'no writes given')
        if not str(st.get('power_loss', '')).strip():
            s.missing('power lost while writing', 'storage.power_loss: which copy survives, and how a broken one is recognised')
    elif any(x.get('stored', True) for x in d.get('setting', [])):
        s.missing('memory writes over the life', '[storage] with endurance from the datasheet')


def words(r):
    return int(r.get('words', WORDS.get(r.get('type', 'u16'), 1)))


def register_rows(d, s):
    regs = d.get('register', [])
    if not regs:
        return
    settings = {x['name']: x for x in d.get('setting', [])}
    used, clash = {}, []
    for r in regs:
        for a in range(r['address'], r['address'] + words(r)):
            if a in used:
                clash.append(f'{a}: {used[a]} and {r["name"]}')
            used[a] = r['name']
    s.row('register addresses', len(regs), 'registers', 'no overlap', *verdict(clash))
    bad, vague = [], []
    for r in regs:
        lo_t, hi_t = TYPES[r.get('type', 'u16')]
        scale = float(r.get('scale', 1))
        st = settings.get(r.get('setting'))
        if r.get('setting') and st is None:
            bad.append(f'{r["name"]}: no setting {r["setting"]!r}')
        src = st if st and 'min' in st else r
        if 'min' in src:
            for v in (float(src['min']), float(src['max'])):
                if not lo_t <= round(v / scale) <= hi_t:
                    bad.append(f'{r["name"]}: {v:g} does not fit {r.get("type", "u16")} at scale {scale:g}')
            if 'unit' not in r and 'unit' not in src:
                vague.append(f'{r["name"]}: unit')
        elif 'enum' not in r and 'bits' not in r and not (st and 'enum' in st):
            vague.append(f'{r["name"]}: range, enum or bits')
        if r.get('states') and set(r.get('enum', {})) != {x['name'] for x in d.get('state', [])}:
            bad.append(f'{r["name"]}: its values are not the states of this file')
        if 'w' in r['access'] and not str(r.get('when_wrong', '') or (st or {}).get('when_wrong', '')).strip():
            vague.append(f'{r["name"]}: answer to a wrong value')
    s.row('registers: type, scale and range agree', len(bad), 'faults', '0', *verdict(bad, vague))


def exchange_ms(p, b):
    """Bus time of one exchange: request, answer, both silences, the node's delay and the host's own gap."""
    if 'tx_bytes' in p:
        chars, gaps = p['tx_bytes'] + p['rx_bytes'], float(b.get('silence_chars', 0))
    else:
        n = int(p['count'])
        chars = {'read': 8 + 5 + 2 * n, 'write_one': 16, 'write_many': 9 + 2 * n + 8}[p['kind']]
        gaps = 3.5
    t_char = float(b['bits_per_char']) / float(b['baud']) * 1e3
    silence = 1.75 if ('tx_bytes' not in p and float(b['baud']) > 19200) else gaps * t_char
    # the first silence runs inside the node's answer time when that is longer
    return chars * t_char + max(float(b['answer_ms']), silence) + max(float(b.get('host_gap_ms', 0)), silence)


def bus_rows(d, s):
    b = d.get('bus')
    if not b:
        return
    need = [k for k in ('baud', 'bits_per_char', 'nodes', 'cycle_ms', 'answer_ms', 'host_gap_ms') if k not in b]
    if need:
        s.missing('bus time', '[bus] ' + ', '.join(need))
        return
    total, parts, count = 0.0, [], 0.0
    readable = {a for r in d.get('register', []) if 'r' in r['access'] for a in range(r['address'], r['address'] + words(r))}
    known = {a for r in d.get('register', []) for a in range(r['address'], r['address'] + words(r))}
    for p in d.get('poll', []):
        t = exchange_ms(p, b)
        n = float(b['nodes']) * float(b['cycle_ms']) / float(p.get('every_ms', b['cycle_ms']))
        total += t * n
        count += n
        parts.append(f'{p["name"]} {t:.1f} ms x {n:.3g}')
        if 'first' in p and known:
            span = range(p['first'], p['first'] + int(p['count']))
            miss = [a for a in span if a not in (readable if p['kind'] == 'read' else known)]
            s.row(f'{p["name"]}: registers exist', f'{span.start} to {span.stop - 1}', '', 'all defined' + (' and readable' if p['kind'] == 'read' else ''),
                  not miss, f'missing or not readable: {miss}' if miss else '')
    if not parts:
        s.missing('bus time', '[[poll]]: what the host reads and writes, and how often')
        return
    lim = float(b['cycle_ms']) * P['bus_load']
    room = f'; room for {(lim - total) / count:.1f} ms more pause per exchange' if total <= lim else ''
    s.row('bus time per cycle', round(total, 1), 'ms', f'<= {lim:g} ms ({P["bus_load"]} x {b["cycle_ms"]:g})',
          (True if sourced(b) else None) if total <= lim else False, '; '.join(parts) + room + '; a node that does not answer costs its timeout on top')
    h = d.get('host_loss')
    if not h:
        s.row('host goes silent', None, '', 'defined', False, '[host_loss]: after how long, and what the board does')
    else:
        after = float(h['after_ms'])
        s.row('host goes silent', after, 'ms', f'> 2 cycles; then: {h["action"]}', after > 2 * float(b['cycle_ms']),
              'one lost message is not a silent host')


def check(d):
    s = Sheet()
    behaviour_rows(d, s)
    reaction_rows(d, s)
    setting_rows(d, s)
    register_rows(d, s)
    bus_rows(d, s)
    constant_rows(d, s)
    question_rows(d, s)
    return s


def table(head, rows):
    cell = lambda v: str(v).replace('|', '/').replace('\n', ' ')
    return ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)] + ['| ' + ' | '.join(cell(c) for c in r) + ' |' for r in rows] + ['']


def tables(d, src):
    out = [f'*Written by operation_check.py from {src}. Change that file, not these tables.*', '']
    if 'state' in d:
        outs = [o['name'] for o in d.get('output', [])]
        out += ['### Outputs in each state', '']
        out += table(['State', *outs, 'What the user sees'],
                     [[x['name'] + (' (after power-up and every reset)' if x.get('initial') else ''),
                       *[x.get('outputs', {}).get(o, '?') for o in outs], x.get('shows', '')] for x in d['state']])
        out += ['### Events', '']
        out += table(['Event', 'Comes from', 'Recognised when'],
                     [[e['name'], e.get('by', 'board'), e.get('when', '')] for e in d.get('event', [])])
        m = matrix(d)

        def answer(st, ev):
            v = m.get((st, ev))
            if not v:
                return '**undefined**'
            v = sorted(v, key=lambda e: e[1].get('guard', 'otherwise') == 'otherwise')
            goes = [('-' if k == 'ignore' else 'stays' if x['to'] == st else x['to'], x.get('guard', 'otherwise')) for k, x in v]
            return goes[0][0] if len(goes) == 1 else '; '.join(f'otherwise {t}' if g == 'otherwise' else f'if {g}: {t}' for t, g in goes)
        names = [x['name'] for x in d['state']]
        out += ['### Next state', '', 'Columns are the state the board is in. A dash: the event is ignored. When two events come together, the upper row wins.', '']
        out += table(['Event', *names], [[e['name'], *[answer(n, e['name']) for n in names]] for e in d.get('event', [])])
        acts = [[' / '.join(many(x['state'])), ' / '.join(many(x['event'])) + (f' ({x["guard"]})' if x.get('guard') else ''), x['to'], x.get('action', ''), x.get('why', '')]
                for x in d.get('on', []) if x.get('action') or x.get('why')]
        if acts:
            out += ['### What is done on the way', ''] + table(['In', 'On', 'Goes to', 'Does', 'Why'], acts)
        ign = [[' / '.join(many(x['state'])), ' / '.join(many(x['event'])), x.get('why', '')] for x in d.get('ignore', [])]
        if ign:
            out += ['### Why events are ignored', ''] + table(['In', 'Event', 'Why'], ign)
    if d.get('reaction'):
        rows = []
        for r in d['reaction']:
            total, parts, _ = reaction_time(r)
            rows.append([r['name'], f'{total:g} ms', f'{r["limit_ms"]:g} ms ({r.get("limit_source", "")})', parts])
        out += ['### Reaction times, worst case', ''] + table(['Cause', 'Total', 'Limit', 'Made up of (ms)'], rows)
    if d.get('constant'):
        out += ['### Constants', ''] + table(['Name', 'Value', 'Why'], [[c['name'], f'{c["value"]} {c.get("unit", "")}'.strip(), c.get('why', '')] for c in d['constant']])
    if d.get('setting'):
        out += ['### Settings', ''] + table(['Setting', 'Range', 'Start value', 'Unit', 'Stored', 'A wrong value'],
            [[x['name'], ', '.join(f'{k} = {v}' for k, v in x['enum'].items()) if 'enum' in x else f'{x["min"]:g} to {x["max"]:g}',
              x['default'], x.get('unit', ''), (f'at most every {x["write_every_s"]:g} s' if 'write_every_s' in x else 'when changed')
              if x.get('stored', True) else 'no', x.get('when_wrong', '')] for x in d['setting']])
    if d.get('register'):
        st = {x['name']: x for x in d.get('setting', [])}
        rows = []
        for r in sorted(d['register'], key=lambda r: r['address']):
            x = st.get(r.get('setting'), r)
            values = ', '.join(f'{v} = {k}' for k, v in (r.get('enum') or r.get('bits') or x.get('enum') or {}).items()) or \
                (f'{x["min"]:g} to {x["max"]:g}' if 'min' in x else '?')
            rows.append([r['address'], r['name'], r['access'], r.get('type', 'u16'), f'{r.get("scale", 1):g} {r.get("unit") or x.get("unit", "")}'.strip(' -'),
                         values, r.get('meaning', '')])
        out += ['### Registers', '', 'Value = number in the register x step.', '']
        out += table(['Address', 'Name', 'Access', 'Type', 'Step and unit', 'Values', 'Meaning'], rows)
    if d.get('bus') and d.get('poll'):
        b = d['bus']
        out += ['### Bus timing', '', f'{b["baud"]} baud, {b["bits_per_char"]} bits per character, {b["nodes"]} nodes, '
                f'each asked every {b["cycle_ms"]:g} ms. A node answers within {b["answer_ms"]:g} ms.', '']
        out += table(['Exchange', 'Time on the bus', 'Every'], [[p['name'], f'{exchange_ms(p, b):.1f} ms', f'{p.get("every_ms", b["cycle_ms"]):g} ms'] for p in d['poll']])
    if d.get('host_loss'):
        h = d['host_loss']
        out += [f'**Host silent for {h["after_ms"]:g} ms:** {h["action"]}', '']
    if questions(d):
        out += ['### Open points', '', 'Nobody has decided these yet. Build the third column, and keep it easy to change.', '']
        out += table(['Where', 'Question', 'Built until answered', 'Who answers'], questions(d))
    return '\n'.join(out)


def write(path, text):
    p = Path(path)
    old = p.read_text() if p.exists() else f'# Operation\n\n{BEGIN}\n{END}\n'
    if old.count(BEGIN) != 1 or old.count(END) != 1 or old.index(BEGIN) > old.index(END):
        raise ValueError(f'{path} needs one line {BEGIN} followed by one line {END}: nothing written')
    p.write_text(old[:old.index(BEGIN)] + BEGIN + '\n' + text + '\n' + old[old.index(END):])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--write', metavar='FILE.md', help='also put the tables into this text')
    a = ap.parse_args(argv)
    try:
        d = worksheet.read(a.file, KEYS, RANGES)
        limits, pnote = load_policy(a.policy)
        P.update(limits)
        s = check(d)
        worksheet.finish(s, d)
        if a.write:
            write(a.write, tables(d, a.file))
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('operation_check', e)
    text, c = worksheet.render('Operation', 'operation_check', d.get('name', Path(a.file).stem), s, pnote)
    print(worksheet.as_json(s, c) if a.json else text)
    if a.write and not a.json:
        print(f'tables written into {a.write}')
    return worksheet.exit_code(c)


if __name__ == '__main__':
    sys.exit(main())
