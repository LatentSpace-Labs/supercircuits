"""plan_tool.py - lint a hardware design plan and keep its progress ledger.

The plan is design/plan.md: one `### T<n> - <title>` heading per task, followed by
`Key: value` lines (Spec, Inputs, Output, Verification, Blocks; optional Check, Expect, Consumes,
Produces, Skill, Owner / reviewer). The one task that is the release itself, if the plan has it, also says
`Gate: release`: release_check.py lets only that task be open.
Progress is design/progress.md, append-only: one `## T<n> - <state> - <date>` entry per event.
The last entry for a task is its state. Nothing is ever edited in place.

    python3 plan_tool.py lint   [--plan design/plan.md]           # also names every requirement of design.md without a task
    python3 plan_tool.py scan                       conflicts between tasks, before the first one starts
    python3 plan_tool.py status [--plan ...] [--progress design/progress.md]
    python3 plan_tool.py start T5
    python3 plan_tool.py brief T5 [--out design/work/T5-brief.md]    (what a subagent needs for one task)
    python3 plan_tool.py check T5                   run the task's Check: and show the result; writes no state
    python3 plan_tool.py trust --by "Priya"         commands of this project may run; without --by, list them
    python3 plan_tool.py done  T5                   run the task's Check: and record it, only if it passes
    python3 plan_tool.py done  T6 --evidence "footprint 0603 on J1, checked against drawing p.4"  (the limits its Check does not test)
    python3 plan_tool.py done  T7 --evidence "design/reviews/sch-revA.md -> 0 open, signed Priya 2026-01-05"
    python3 plan_tool.py note  T5 --kind minor --text "report has no plot of the cold corner"
    python3 plan_tool.py finish                     everything the person must see at the end, complete
    python3 plan_tool.py stop  T3 --kind verification --reason "trip 8.0 A, needs 9.5-10.5 A"
    python3 plan_tool.py replace T2 --with T15 --reason "switch moved to the high side"   (T15 is already in the plan)
    python3 plan_tool.py risk  T3 --why "another surge level changes D1 only" --if-wrong "swap D1, same footprint" --open "surge level from the standard"
                                                    (stays stopped, but later tasks may start; the final report leads with it)
    python3 plan_tool.py rule  T3 --by "Priya" --decision "accept until CR-4 lands" --open "R1-R4 to 0.08 ohm (CR-4)"
    python3 plan_tool.py decide T5 --decision "U5 = EXL3301" --why "both pass; 12 K cooler" --if-wrong "swap U5, same footprint"
    python3 plan_tool.py review D1 --by "Priya" --outcome accepted      (or: review all ...)

A decision is a choice the agent made among options that all meet the task's verification. It
never changes a task's state, so it cannot release a failing task. Each one waits for a named
person: `status` lists it and release_check.py flags it until `review` records accepted or changed.

Check: is one command, run from the current folder (the project root). The checkers of this plugin (one, or several joined
with &&) run directly, always from this plugin's own scripts folder and without a shell, so nothing else can ride along.
Any other command, such as the project's own analysis script, can do whatever your account can. It runs only
after a person has seen the commands and trusted the project folder on this computer: `trust` lists them, `trust --by <name>` records it
in ~/.config/supercircuits/trusted.json. Trust covers the folder, also commands and scripts added to it later. A project from somebody
else is not trusted until then, whatever its own files say. A check passes when it exits
0, prints no non-zero FAIL, ERROR or UNVERIFIED count, and its output contains the Expect: text if
the task has one. A check may also end with exit 3, "0 FAIL, n UNVERIFIED": it passes when the plan said so
(Expect: contains "0 FAIL") and done names every such row, one --unverified "row: why it is open, who closes it" each.
Those rows stay open items. The output is kept in design/work/<task>-check.txt. A task without a Check: (a
sign-off, a research task) needs --evidence, and `finish` lists it as not run by the tool.
Consumes: and Produces: are the values and files a task takes in and hands on, by exact name,
separated by semicolons; `scan` compares them.

A Check often tests only part of the Verification. When the Verification lists several limits
(separated by semicolons), done also needs --evidence with the result of each limit the Check does
not test.

States: started, done, stopped, at risk, ruled, replaced. `done` and `ruled` release the tasks a task blocks;
`stopped` holds them; `at risk` lets them start while the question waits for a person, and never counts as finished; what a `replaced` task blocks waits for its replacement instead. A ruling needs a named person (not the agent) and lists what stays open.
Exit codes: 0 ok, 1 lint errors or refused, 2 bad input.
Python 3.11+, standard library only.
"""
import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design_check as dc  # noqa: E402
from worksheet import AGENT_NAMES, named_person  # noqa: E402, F401

# The plugin's own checks: they read the project and print a verdict. The value is the subcommands that do only that.
OWN = {**{f'{n}_check.py': None for n in ('analog', 'converter', 'design', 'gate_drive', 'hv_emc', 'interface', 'ledger', 'mcu', 'operation', 'package', 'pdn',
                                          'protection', 'release', 'thermal')},
       'evidence.py': {'check'}, 'kicad_netlist.py': None, 'doc_check.py': {'check'}, 'enclosure_check.py': {'check'}, 'fixture_check.py': {'access', 'check', 'points'},
       'pcb_tool.py': {'check', 'lint', 'loop', 'sizes'}, 'sch_tool.py': {'check', 'lint'}, 'sch_doc.py': {'check'}}
REQUIRED = ('Spec', 'Inputs', 'Output', 'Verification', 'Blocks')
STOP_KINDS = {
    'verification': 'verification failed or came back UNVERIFIED',
    'input': 'an input changed, is missing, or is an unretired assumption the result hinges on',
    'plan': 'the task cannot be done as written: spec, architecture or plan change needed',
    'irreversible': 'the next step is irreversible or outside the session (order, release, power-up)',
}
# A verification needs something checkable: a number, a comparison, a count, or a script that passes.
CRITERION = re.compile(r'(\d|<=|>=|<|>|=|\b0 (errors?|fail|unverified)\b|\bpass(es)?\b|\bwithin\b|\bcomplete\b|\bclosed\b|\bevidenced\b|\bevery\b|\ball\b|\bsigned\b|\bapproved\b)', re.I)
VAGUE = re.compile(r'^\s*(check|review|verify|ok|looks good|done|tbd|n/?a|sanity check)\.?\s*$', re.I)
FAILED = re.compile(r'\b([1-9]\d*)\s+(FAIL|ERRORS?|UNVERIFIED|STALE)\b', re.I)
HEAD = re.compile(r'^###\s+(T\d+)\s*[-:]\s*(.+?)\s*$')
FIELD = re.compile(r'^([A-Za-z][A-Za-z /]*?)\s*:\s*(.*)$')
DECIDED = re.compile(r'^##\s+(D\d+)\s+-\s+decided\b.*\((T\d+)\)\s*$', re.I)
REVIEWED = re.compile(r'^##\s+(D\d+)\s+-\s+(accepted|changed)\b', re.I)
NOTE = re.compile(r'^##\s+(N\d+)\s+-\s+(minor|parked|fix)\b.*\((T\d+)\)\s*$', re.I)
SCRIPTED = re.compile(r'\w\.(py|sh|cir)\b|kicad-cli|ngspice', re.I)
ENTRY = re.compile(r'^##\s+(T\d+)\s+-\s+(started|done|stopped|at risk|ruled|replaced)\b', re.I)


def parse_plan(text):
    tasks, order, cur = {}, [], None
    for n, line in enumerate(text.splitlines(), 1):
        m = HEAD.match(line)
        if m:
            tid = m.group(1)
            if tid in tasks:
                raise ValueError(f'line {n}: duplicate task id {tid}')
            cur = tasks[tid] = {'id': tid, 'title': m.group(2), 'line': n, 'fields': {}}
            order.append(tid)
            continue
        if line.startswith('#'):
            cur = None
            continue
        m = FIELD.match(line)
        if cur is not None and m:
            key = m.group(1).strip().split(' /')[0].strip().title()
            cur['fields'][key] = m.group(2).strip()
    return tasks, order


def blocks_of(task):
    raw = task['fields'].get('Blocks', '')
    return re.findall(r'\bT\d+\b', raw)


def predecessors(tasks):
    pred = {t: [] for t in tasks}
    for tid, t in tasks.items():
        for b in blocks_of(t):
            if b in pred:
                pred[b].append(tid)
    return pred


def release_tasks(tasks):
    """The task that is the release itself: marked in the plan, never guessed from its title."""
    return [t for t, v in tasks.items() if v['fields'].get('Gate', '').strip().lower() == 'release']


def lint(tasks, order):
    errs = []
    if not tasks:
        return ['no tasks: expected "### T<n> - <title>" headings']
    for tid in order:
        t = tasks[tid]
        f = t['fields']
        where = f'{tid} (line {t["line"]})'
        for key in REQUIRED:
            if not f.get(key):
                errs.append(f'{where}: missing "{key}:"')
        if f.get('Gate') and tid not in release_tasks(tasks):
            errs.append(f'{where}: "Gate: {f["Gate"]}" is not known; the only one is "Gate: release"')
        v = f.get('Verification', '')
        if v and (VAGUE.match(v) or not CRITERION.search(v)):
            errs.append(f'{where}: verification "{v}" has no pass criterion (a number, a limit, a count or a script that must pass)')
        for b in blocks_of(t):
            if b not in tasks:
                errs.append(f'{where}: blocks unknown task {b}')
            if b == tid:
                errs.append(f'{where}: blocks itself')
    if len(release_tasks(tasks)) > 1:
        errs.append(f'more than one task says "Gate: release": {", ".join(release_tasks(tasks))}')
    # cycle check (Kahn)
    pred = predecessors(tasks)
    indeg = {t: len(p) for t, p in pred.items()}
    queue = [t for t in order if indeg[t] == 0]
    seen = 0
    while queue:
        t = queue.pop(0)
        seen += 1
        for b in blocks_of(tasks[t]):
            if b in indeg:
                indeg[b] -= 1
                if indeg[b] == 0:
                    queue.append(b)
    if seen < len(tasks):
        cyc = sorted(t for t, d in indeg.items() if d > 0)
        errs.append(f'dependency cycle among {", ".join(cyc)}')
    return errs


def warnings(tasks, order):
    out = []
    for tid in order:
        f = tasks[tid]['fields']
        if SCRIPTED.search(f.get('Verification', '')) and not f.get('Check'):
            out.append(f'{tid} (line {tasks[tid]["line"]}): verification names a script but there is no "Check:" '
                       'command, so "done" cannot run it')
    return out


def without_task(tasks, plan, dropped=()):
    """Requirements of the design beside the plan that no task names in its Spec line. "REQ-C1 to REQ-C4" names four."""
    f = next((f for f in (Path(plan).parent / n for n in ('design.md', 'spec.md')) if f.exists()), None)
    ids = dc.requirement_ids(f.read_text(encoding='utf-8')) if f else []
    named = set()
    for t, v in tasks.items():
        if t not in dropped:
            spec = v['fields'].get('Spec', '')
            named |= set(dc.ID.findall(spec))
            for a, b in re.findall(r'(REQ-[A-Z]*\d+[a-z]?)\s*(?:to|-|–|\.\.+)\s*(REQ-[A-Z]*\d+[a-z]?)', spec):
                if a in ids and b in ids:
                    named |= set(ids[ids.index(a):ids.index(b) + 1])
    return [i for i in ids if i not in named]


def items_of(task, key):
    """Names in a Consumes or Produces line: the first word of each ';'-separated item."""
    raw = task['fields'].get(key, '')
    if re.match(r'^\s*(none|-|n/?a)?\s*$', raw, re.I):
        return []
    return [re.split(r'[\s(=:,]', i.strip().strip('`'), maxsplit=1)[0].strip('`') for i in raw.split(';') if i.strip()]


def files_of(task):
    return set(re.findall(r'[\w./<>-]+\.\w+', task['fields'].get('Output', '')))


def upstream(tasks):
    """{task: every task that must finish before it}, following Blocks all the way back."""
    pred = predecessors(tasks)
    out = {}
    for t in tasks:
        seen, todo = set(), list(pred[t])
        while todo:
            p = todo.pop()
            if p not in seen:
                seen.add(p)
                todo += pred[p]
        out[t] = seen
    return out


def scan(tasks, order, dropped=()):
    """Rows (level, tasks, what) for every pair of tasks that shares a file or a named value.
    Files that several tasks add to in a fixed order (ledger, parts list) get one row, not one per pair."""
    order = [t for t in order if t not in dropped]
    rows, up, makers = [], upstream(tasks), {}
    for t in order:
        for name in items_of(tasks[t], 'Produces'):
            makers.setdefault(name, []).append(t)
    for name, ts in makers.items():
        if len(ts) > 1:
            rows.append(('CONFLICT', '+'.join(ts), f'{name} is produced by more than one task: give it one owner'))
    for t in order:
        for name in items_of(tasks[t], 'Consumes'):
            src = [m for m in makers.get(name, []) if m != t]
            if not src:
                rows.append(('LOOK', t, f'{name} is produced by no task: confirm it is already in the spec or ledger'))
            for m in src:
                ok = m in up[t]
                rows.append(('ok' if ok else 'ORDER', f'{m}->{t}',
                             f'{name}' + ('' if ok else f': {t} uses it but does not wait for {m}; add it to {m} Blocks')))
    writers = {}
    for t in order:
        for name in files_of(tasks[t]):
            writers.setdefault(name, []).append(t)
    for name, ts in sorted(writers.items()):
        loose = [(a, b) for i, a in enumerate(ts) for b in ts[i + 1:] if a not in up[b] and b not in up[a]]
        rows += [('CONFLICT', f'{a}+{b}', f'both write {name} and may run in any order') for a, b in loose]
        if len(ts) > 1 and not loose:
            rows.append(('LOOK', f'{len(ts)} tasks', f'{", ".join(ts)} write {name}, one after another: each must add to it, not replace it'))
    return rows


def allows_unverified(task):
    """The plan accepts rows without a verdict: its Expect asks for 0 FAIL and says nothing about 0 UNVERIFIED."""
    want = task['fields'].get('Expect', '')
    return bool(re.search(r'\b0 FAIL', want)) and not re.search(r'\b0 UNVERIFIED', want)


def open_rows(text):
    """How many UNVERIFIED rows a check counts in its last summary."""
    found = re.findall(r'\b(\d+)\s+UNVERIFIED\b', text)
    return int(found[-1]) if found else 0


def command(task):
    cmd = task['fields'].get('Check', '').strip()
    return cmd[1:-1] if len(cmd) > 1 and cmd[0] == cmd[-1] == '`' else cmd


def own_steps(cmd):
    """The command as argument lists if it is made of the plugin's own checks and nothing else, otherwise None."""
    if re.search(r'[|;&<>$`\n\\*?(){}!#]', cmd.replace('<plugin>', '').replace('&&', ' ')):
        return None
    steps = []
    for part in cmd.split('&&'):
        try:
            words = [os.path.expanduser(w) for w in shlex.split(part)]
        except ValueError:
            return None
        if len(words) < 2 or not re.fullmatch(r'python(3(\.\d+)?)?(\.exe)?', words[0]):
            return None
        path = words[1].replace('<plugin>', str(HERE.parent))
        name = Path(path).name
        # an update moves the plugin, so a path that is gone still means its script; one that exists elsewhere is somebody else's file
        if name not in OWN or Path(path).exists() and Path(path).resolve() != HERE / name:
            return None
        if any(w.startswith(('-o', '--o')) for w in words[2:]):        # writes a file; argparse takes --ou for --out too
            return None
        if OWN[name] and not (len(words) > 2 and (words[2] in OWN[name] or words[2].endswith('.toml'))):
            return None
        steps.append([sys.executable, str(HERE / name), *words[2:]])
    return steps


def trust_file():
    base = os.environ.get('SUPERCIRCUITS_CONFIG') or Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'supercircuits'
    return Path(base) / 'trusted.json'


def project_of(plan):
    folder = Path(plan).resolve().parent
    return str(folder.parent if folder.name == 'design' else folder)


def trusted():
    try:
        d = json.loads(trust_file().read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def run_command(cmd):
    """(exit code, output). && goes on after 0 only, as in a shell."""
    steps, text = own_steps(cmd), ''
    try:
        if steps is None:
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=1800)
            return p.returncode, p.stdout + p.stderr
        for step in steps:
            p = subprocess.run(step, capture_output=True, text=True, timeout=1800)
            text += p.stdout + p.stderr
            if p.returncode:
                break
        return p.returncode, text
    except subprocess.TimeoutExpired:
        return 124, text + 'timed out after 1800 s'


def run_check(tasks, tid, workdir):
    """(passed, summary, output file). The tool runs the command, so a result cannot be typed in."""
    f = tasks[tid]['fields']
    cmd = command(tasks[tid])
    code, text = run_command(cmd)
    out = workdir / f'{tid}-check.txt'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f'$ {cmd}\n{text}\n[exit {code}]\n')
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    tail = next((ln for ln in reversed(lines) if re.search(r'FAIL|PASS|error', ln, re.I)), lines[-1] if lines else '(no output)')
    want = f.get('Expect', '').strip().strip('`')
    why = ''
    rows_open = code == 3 and allows_unverified(tasks[tid]) and open_rows(text)
    bad = [m for m in FAILED.finditer(text) if not (rows_open and m.group(2).upper() == 'UNVERIFIED')]
    if code and not rows_open:
        why = f'exit {code}'
    elif bad:
        why = f'output reports {bad[0].group(0)}'
    elif want and want not in text:
        why = f'expected text {want!r} not in the output'
    return not why, f'{cmd} -> exit {code}; {tail}' + (f'  [{why}]' if why else ''), out


def parse_notes(text):
    out, cur = [], None
    for line in text.splitlines():
        m = NOTE.match(line)
        if m:
            cur = {'id': m.group(1), 'kind': m.group(2).lower(), 'task': m.group(3), 'text': ''}
            out.append(cur)
        elif line.startswith('## '):
            cur = None
        elif cur is not None and line.strip():
            cur['text'] += (' ' if cur['text'] else '') + line.strip()
    return out


def finish_report(tasks, order, rows, log, opens, decisions):
    """Everything a person has to see at the end of a plan. Complete by construction."""
    notes = parse_notes(log)
    typed = [t for t, s, _ in rows if s == 'done' and 'not run by the tool' in last_entry(log, t)]
    out = []

    def part(title, items):
        out.extend([f'## {title} ({len(items)})'] + ([f'- {i}' for i in items] or ['none']) + [''])
    part('Built on an open question, needs a person first', [
        f'{t}: {tasks[t]["title"]}. Open: {"; ".join(opens.get(t, ["?"]))}. ' + ' '.join(
            ln for ln in last_entry(log, t).splitlines() if ln.startswith(('Why:', 'If wrong:'))) for t, s, _ in rows if s == 'at risk'])
    part('Not finished', [f'{t} {s}: {tasks[t]["title"]}' + (f' [{n}]' if n else '') for t, s, n in rows if not released(s) and s != 'at risk'])
    part('Accepted by a person with items still open', [f'{t}: {o}' for t, v in opens.items() if dict((r[0], r[1]) for r in rows).get(t) == 'ruled' for o in v])
    part('Checked with rows that nothing has verified yet', [f'{t}: {o}' for t, v in opens.items() if dict((r[0], r[1]) for r in rows).get(t) == 'done' for o in v])
    full = {}
    cur = None
    for line in log.splitlines():
        m = DECIDED.match(line)
        if m:
            cur = full.setdefault(m.group(1), {})
        elif line.startswith('## '):
            cur = None
        elif cur is not None and ': ' in line:
            k, v = line.split(': ', 1)
            cur[k] = v
    part('Decisions the agent made', [f'{d} ({v["task"]}, {v["state"]}): {v["decision"]} Why: {full[d].get("Why", "?")}. '
                                      f'If wrong: {full[d].get("If wrong", "?")}' for d, v in decisions.items()])
    part('Findings left as they are', [f'{n["id"]} ({n["task"]}) {n["text"]}' for n in notes if n['kind'] == 'parked'])
    part('Minor points put off', [f'{n["id"]} ({n["task"]}) {n["text"]}' for n in notes if n['kind'] == 'minor'])
    part('Done on stated evidence, not run by the tool', [f'{t}: {tasks[t]["title"]}' for t in typed])
    return '\n'.join(out)


def parse_progress(text):
    state, opens = {}, {}
    cur = None
    for line in text.splitlines():
        m = ENTRY.match(line)
        if m:
            cur = m.group(1)
            state[cur] = m.group(2).lower()
            opens.pop(cur, None)
            continue
        if line.startswith('## '):
            cur = None
            continue
        if cur and state.get(cur) in ('ruled', 'done', 'at risk') and line.startswith('Open:'):
            opens.setdefault(cur, []).append(line[5:].strip())
    return state, opens


def parse_decisions(text):
    """{D id: {task, decision, state}}; state is 'awaiting review', 'accepted' or 'changed'."""
    out, cur = {}, None
    for line in text.splitlines():
        m = DECIDED.match(line)
        if m:
            cur = m.group(1)
            out[cur] = {'task': m.group(2), 'decision': '', 'state': 'awaiting review'}
            continue
        m = REVIEWED.match(line)
        if m and m.group(1) in out:
            out[m.group(1)]['state'] = m.group(2).lower()
        if line.startswith('## '):
            cur = None
        elif cur and line.startswith('Decision:'):
            out[cur]['decision'] = line[9:].strip()
    return out


def last_entry(log, tid):
    """The latest progress entry for a task, without its heading, or ''."""
    found, cur = '', None
    for line in log.splitlines():
        if line.startswith('## '):
            m = ENTRY.match(line)
            cur = m and m.group(1) == tid
            if cur:
                found = ''
            continue
        if cur and line.strip():
            found += line + '\n'
    return found.rstrip()


def make_brief(text, log, tasks, order, tid):
    """Plan header (everything before the first task), the task as written, and what it builds on."""
    lines = text.splitlines()
    first = min(t['line'] for t in tasks.values()) - 1
    start = tasks[tid]['line'] - 1
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'^#{1,3}\s', lines[i])), len(lines))
    out = [f'# Brief for {tid}', '', '## From the plan', '\n'.join(lines[1:first]).strip() or '(no header)', '',
           '## Your task', '\n'.join(lines[start:end]).strip(), '', '## Results it builds on']
    pred = predecessors(tasks)[tid]
    for p in pred:
        out += [f'{p} - {tasks[p]["title"]}', last_entry(log, p) or '(no entry yet)', '']
    if not pred:
        out += ['none', '']
    out += ['## Added by the coordinator', '(applicable spec, ledger and policy rows; how ambiguities were settled; what is ruled out)', '']
    return '\n'.join(out)


def released(s):
    return s in ('done', 'ruled', 'replaced')


def replacements(log):
    """{replaced task: the task that took over}, read from the progress log."""
    return {m.group(1): m.group(2) for m in re.finditer(r'^## (T\d+) - replaced\b.*\nWith: (T\d+)$', log, re.M)}


def classify(tasks, order, state, swaps=None):
    swaps = swaps or {}
    pred = {}
    for t, ps in predecessors(tasks).items():
        now = []
        for p in ps:
            while state.get(p) == 'replaced' and p in swaps:
                p = swaps[p]
            if p != t and p not in now:
                now.append(p)
        pred[t] = now

    def held_by(tid):
        return [p for p in pred[tid] if not released(state.get(p)) and state.get(p) != 'at risk']
    rows = []
    for tid in order:
        s = state.get(tid)
        if s == 'replaced':
            rows.append((tid, s, f'by {swaps.get(tid, "?")}'))
        elif released(s):
            stale = [p for p in pred[tid] if state.get(p) == 'stopped']
            rows.append((tid, s, f'upstream {", ".join(stale)} stopped: re-verify' if stale else ''))
        elif s == 'stopped':
            rows.append((tid, 'stopped', 'needs a ruling or a plan change'))
        elif s == 'at risk':
            rows.append((tid, s, 'later tasks go on; needs a ruling'))
        else:
            wait = held_by(tid)
            if wait:
                rows.append((tid, 'waiting', 'on ' + ', '.join(wait)))
            else:
                rows.append((tid, s or 'ready', ''))
    return rows


def append(progress, text):
    p = Path(progress)
    old = p.read_text() if p.exists() else '# Progress\n'
    if not old.endswith('\n'):
        old += '\n'
    with open(p, 'w') as fh:
        fh.write(old + '\n' + text.rstrip() + '\n')


def today():
    return dt.date.today().isoformat()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['lint', 'status', 'start', 'done', 'stop', 'rule', 'decide', 'review', 'brief',
                                     'scan', 'check', 'note', 'finish', 'replace', 'risk', 'trust'])
    ap.add_argument('task', nargs='?')
    ap.add_argument('--plan', default='design/plan.md')
    ap.add_argument('--progress', default='design/progress.md')
    ap.add_argument('--evidence', action='append', default=[])
    ap.add_argument('--kind', help='stop: ' + ', '.join(sorted(STOP_KINDS)) + '; note: minor, parked, fix')
    ap.add_argument('--text')
    ap.add_argument('--with', dest='with_task', help='replace: the task that takes over')
    ap.add_argument('--reason')
    ap.add_argument('--by')
    ap.add_argument('--decision')
    ap.add_argument('--out', help='brief: file to write (default work/T<n>-brief.md beside the plan)')
    ap.add_argument('--why')
    ap.add_argument('--if-wrong', dest='if_wrong')
    ap.add_argument('--outcome', choices=['accepted', 'changed'])
    ap.add_argument('--unverified', action='append', default=[], help='done: one per UNVERIFIED row of the check')
    ap.add_argument('--open', action='append', default=[])
    ap.add_argument('--date', default=None, help='entry date (default today)')
    a = ap.parse_args(argv)

    try:
        plan_text = Path(a.plan).read_text()
        tasks, order = parse_plan(plan_text)
    except FileNotFoundError:
        print(f'cannot read {a.plan}', file=sys.stderr)
        return 2
    except ValueError as e:
        print(f'ERROR  {e}')
        return 1
    errs = lint(tasks, order)
    if a.cmd == 'lint':
        for e in errs:
            print(f'ERROR  {e}')
        for w in warnings(tasks, order):
            print(f'WARN   {w}')
        done = Path(a.progress).read_text() if Path(a.progress).exists() else ''
        for i in without_task(tasks, a.plan, replacements(done)):
            print(f'WARN   {i}: no task names it in its Spec line, so nobody will design or check it')
        print(f'{len(tasks)} task(s), {len(errs)} error(s)')
        return 1 if errs else 0
    if errs:
        print(f'plan has {len(errs)} lint error(s); run "plan_tool.py lint" and fix the plan first')
        return 1

    if a.cmd == 'trust':
        other = [(t, command(tasks[t])) for t in order if tasks[t]['fields'].get('Check') and own_steps(command(tasks[t])) is None]
        for t, cmd in other:
            print(f'{t:<5}{cmd}')
        print(f'{len(other)} command(s) that are not the plugin\'s own checks')
        if a.by is None:
            print('Nothing was changed. After a person has seen them: trust --by <their name>')
            return 0
        if not named_person(a.by):
            print('REFUSED  trust needs --by <person, not the agent>', file=sys.stderr)
            return 2
        f = trust_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({**trusted(), project_of(a.plan): {'by': a.by, 'date': a.date or today()}}, indent=1) + '\n', encoding='utf-8')
        print(f'{project_of(a.plan)} trusted by {a.by}, recorded in {f}')
        return 0

    prog = Path(a.progress)
    log = prog.read_text() if prog.exists() else ''
    state, opens = parse_progress(log)
    if a.cmd == 'scan':
        found = scan(tasks, order, [t for t, s in state.items() if s == 'replaced'])
        for level, who, what in found:
            print(f'{level:<9}{who:<10}{what}')
        bad = sum(level in ('CONFLICT', 'ORDER') for level, _, _ in found)
        print(f'{len(order)} task(s), {len(found)} shared item(s), {bad} conflict(s)')
        if not found:
            print('no task has Consumes:, Produces: or a shared output file, so nothing was compared')
        return 1 if bad else 0

    decisions = parse_decisions(log)
    rows = classify(tasks, order, state, replacements(log))
    if a.cmd == 'status':
        for tid, s, note in rows:
            print(f'{tid:<5}{s:<9}{tasks[tid]["title"]}' + (f'  [{note}]' if note else ''))
            for o in opens.get(tid, []):
                print(f'{"":14}open: {o}')
        ready = [t for t, s, _ in rows if s in ('ready', 'started')]
        print('next: ' + (', '.join(ready) if ready else 'none (all done, or held by a stop)'))
        n_open = sum(len(v) for v in opens.values())
        if n_open:
            print(f'open items: {n_open} (each must close before release)')
        waiting = {d: v for d, v in decisions.items() if v['state'] == 'awaiting review'}
        if waiting:
            print(f'decisions awaiting review: {len(waiting)}')
            for d, v in waiting.items():
                print(f'  {d:<4}({v["task"]}) {v["decision"]}')
        return 0

    date = a.date or today()
    if a.cmd == 'finish':
        print(finish_report(tasks, order, rows, log, opens, decisions))
        return 0 if all(released(s) for _, s, _ in rows) else 1
    if a.cmd == 'review':
        if not named_person(a.by) or not a.outcome:
            print('REFUSED  a review needs --by <person, not the agent> and --outcome accepted|changed', file=sys.stderr)
            return 2
        ids = [d for d, v in decisions.items() if v['state'] == 'awaiting review'] if a.task == 'all' else [a.task]
        if not ids or any(d not in decisions for d in ids):
            print(f'no such decision {a.task!r}' if ids else 'no decisions awaiting review', file=sys.stderr)
            return 2
        if a.outcome == 'changed' and not a.decision:
            print('REFUSED  changed needs --decision: what the person wants instead', file=sys.stderr)
            return 2
        for d in ids:
            append(a.progress, f'## {d} - {a.outcome} - {date}\nBy: {a.by}' + (f'\nInstead: {a.decision}' if a.decision else ''))
            print(f'{d} {a.outcome} by {a.by}' + (f'; re-open {decisions[d]["task"]} with "stop {decisions[d]["task"]} --kind plan"'
                                                 if a.outcome == 'changed' else ''))
        return 0

    if not a.task or a.task not in tasks:
        print(f'unknown task {a.task!r}', file=sys.stderr)
        return 2
    tid = a.task
    row = {t: (s, n) for t, s, n in rows}[tid]
    title = tasks[tid]['title']
    verif = tasks[tid]['fields'].get('Verification', '')

    if a.cmd in ('check', 'done') and tasks[tid]['fields'].get('Check') and own_steps(command(tasks[tid])) is None and project_of(a.plan) not in trusted():
        print(f'REFUSED  {tid} runs a command that is not one of the plugin\'s own checks, and nobody has trusted this project on this computer:\n'
              f'  {command(tasks[tid])}\nIt can do whatever your account can. Show the person the list from "plan_tool.py trust", then record their yes: trust --by <name>')
        return 1

    if a.cmd == 'brief':
        if row[0] == 'waiting':
            print(f'REFUSED  {tid} is waiting {row[1]}: its inputs do not exist yet')
            return 1
        out = Path(a.out) if a.out else Path(a.plan).parent / 'work' / f'{tid}-brief.md'
        if out.exists():
            print(f'REFUSED  {out} exists: edit it, or name another file with --out')
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(make_brief(plan_text, log, tasks, order, tid))
        print(out)
        return 0
    if a.cmd == 'check':
        if not tasks[tid]['fields'].get('Check'):
            print(f'{tid} has no "Check:" command', file=sys.stderr)
            return 2
        ok, summary, out = run_check(tasks, tid, Path(a.plan).parent / 'work')
        print(f'{"PASS" if ok else "FAIL"}  {summary}\nfull output: {out}')
        return 0 if ok else 1
    if a.cmd == 'note':
        if a.kind not in ('minor', 'parked', 'fix') or not a.text:
            print('REFUSED  a note needs --kind minor|parked|fix and --text', file=sys.stderr)
            return 2
        nid = f'N{max([int(n["id"][1:]) for n in parse_notes(log)], default=0) + 1}'
        append(a.progress, f'## {nid} - {a.kind} - {date} ({tid})\n{a.text}')
        print(f'{nid} ({a.kind}) recorded for {tid}')
        return 0
    if a.cmd == 'replace':
        if a.with_task not in tasks or a.with_task == tid or not a.reason:
            print('REFUSED  replace needs --with <another task that is in the plan> and --reason', file=sys.stderr)
            return 2
        if state.get(a.with_task) == 'replaced':
            print(f'REFUSED  {a.with_task} was itself replaced', file=sys.stderr)
            return 1
        ids = [set(re.findall(r'\b[A-Z]+-\w+', tasks[t]['fields'].get('Spec', ''))) for t in (tid, a.with_task)]
        if ids[0] - ids[1]:
            print(f'REFUSED  {a.with_task} does not cover {", ".join(sorted(ids[0] - ids[1]))} from the Spec line of {tid}')
            return 1
        append(a.progress, f'## {tid} - replaced - {date}\nWith: {a.with_task}\nReason: {a.reason}')
        print(f'{tid} replaced by {a.with_task}; what it blocked now waits for {a.with_task}')
        return 0
    if a.cmd in ('start', 'done'):
        if row[0] == 'waiting':
            print(f'REFUSED  {tid} is {row[0]} {row[1]}: finish or rule those first')
            return 1
        if row[0] in ('stopped', 'at risk'):
            print(f'REFUSED  {tid} is {row[0]}: it needs a ruling (rule {tid} --by ...) or a plan change')
            return 1
        if released(row[0]):
            print(f'REFUSED  {tid} is already {row[0]}')
            return 1
    if a.cmd == 'start':
        append(a.progress, f'## {tid} - started - {date}\nTask: {title}\nVerification to meet: {verif}')
        print(f'{tid} started. Verification to meet: {verif}')
        return 0
    if a.cmd == 'done':
        ran = ''
        if tasks[tid]['fields'].get('Check'):
            ok, summary, out = run_check(tasks, tid, Path(a.plan).parent / 'work')
            if not ok:
                print(f'REFUSED  the check did not pass: {summary}\nfull output: {out}\n'
                      f'Fix the work, or use "stop {tid} --kind verification".')
                return 1
            if ';' in verif.strip(' ;') and not a.evidence:
                print(f'REFUSED  the check passed ({summary}), but the verification lists several limits:\n  {verif}\n'
                      'Add --evidence with the result of each limit the check does not test, or "all limits are in the '
                      f'check". A limit that is missed is not done: "stop {tid} --kind verification".')
                return 1
            n = open_rows(out.read_text())
            if n and allows_unverified(tasks[tid]):
                rows_ = [ln.strip() for ln in out.read_text().splitlines() if 'UNVERIFIED' in ln and not re.search(r'\d+\s+UNVERIFIED', ln)]
                if len(a.unverified) < n or any(':' not in u for u in a.unverified):
                    print(f'REFUSED  the check leaves {n} rows UNVERIFIED. Name each with --unverified "row: why it is open, who closes it":\n  '
                          + '\n  '.join(rows_[:20]))
                    return 1
            ran = f'Check: {summary}\nOutput: {out}\n' + ''.join(f'Open: {u}\n' for u in a.unverified)
        elif not a.evidence:
            print('REFUSED  this task has no "Check:" to run, so done needs --evidence: the document or command '
                  'and its result against the verification')
            return 1
        bad = [e for e in a.evidence if FAILED.search(e)]
        if bad:
            print(f'REFUSED  evidence reports failures or UNVERIFIED rows: {bad[0]!r}. '
                  f'Use "stop {tid} --kind verification" or get a ruling.')
            return 1
        ev = '\n'.join(f'Evidence{"" if ran else " (not run by the tool)"}: {e}' for e in a.evidence)
        append(a.progress, f'## {tid} - done - {date}\nVerification: {verif}\n{ran}{ev}')
        print(f'{tid} done.' + (f' {ran.splitlines()[0]}' if ran else ''))
        return 0
    if a.cmd == 'stop':
        if a.kind not in STOP_KINDS or not a.reason:
            print('REFUSED  stop needs --kind (' + ', '.join(sorted(STOP_KINDS)) + ') and --reason', file=sys.stderr)
            return 2
        held = [t for t in order if tid in predecessors(tasks)[t]]
        ev = '\n'.join(f'Evidence: {e}' for e in a.evidence)
        append(a.progress, f'## {tid} - stopped - {date}\nStop: {a.kind} - {STOP_KINDS[a.kind]}\n'
                           f'Reason: {a.reason}\n' + (ev + '\n' if ev else '') +
               f'Holds: {", ".join(held) if held else "nothing"}\nNeeds: a ruling by a named person, or a plan change')
        print(f'{tid} stopped ({a.kind}); holds {", ".join(held) if held else "nothing"}')
        return 0
    if a.cmd == 'risk':
        if row[0] != 'stopped':
            print(f'REFUSED  {tid} is {row[0]}, not stopped: stop it first, with its reason')
            return 1
        if re.search(r'^Stop: irreversible\b', last_entry(log, tid), re.M):
            print('REFUSED  it is stopped before a step that cannot be undone: only a person can release that')
            return 1
        if not (a.why and a.if_wrong and a.open):
            print('REFUSED  risk needs --why (how little the later tasks depend on it), --if-wrong (what is done again) and --open (what a person must settle)', file=sys.stderr)
            return 2
        append(a.progress, f'## {tid} - at risk - {date}\nWhy: {a.why}\nIf wrong: {a.if_wrong}\n' + '\n'.join(f'Open: {o}' for o in a.open))
        print(f'{tid} stays open for a person; the tasks after it may start')
        return 0
    if a.cmd == 'decide':
        if not (a.decision and a.why and a.if_wrong):
            print('REFUSED  decide needs --decision, --why and --if-wrong (what it costs to undo)', file=sys.stderr)
            return 2
        did = f'D{max([int(d[1:]) for d in decisions], default=0) + 1}'
        append(a.progress, f'## {did} - decided - {date} ({tid})\nDecision: {a.decision}\nWhy: {a.why}\nIf wrong: {a.if_wrong}')
        print(f'{did} recorded for {tid}; awaiting review by a person. {tid} is still {row[0]}.')
        return 0
    if a.cmd == 'rule':
        if not a.by or not a.decision:
            print('REFUSED  a ruling needs --by <person> and --decision', file=sys.stderr)
            return 2
        if not named_person(a.by):
            print(f'REFUSED  {a.by!r} cannot make a ruling: accepting a failure is a person\'s decision. '
                  'Use "decide" for a choice among options that pass.', file=sys.stderr)
            return 1
        if not a.open:
            print('REFUSED  a ruling must list what stays open (--open), or the task is simply done', file=sys.stderr)
            return 1
        opens_txt = '\n'.join(f'Open: {o}' for o in a.open)
        append(a.progress, f'## {tid} - ruled - {date}\nBy: {a.by}\nDecision: {a.decision}\n{opens_txt}')
        print(f'{tid} ruled by {a.by}; {len(a.open)} open item(s) carried')
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
