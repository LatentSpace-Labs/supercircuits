#!/usr/bin/env bash
# Build one workspace per scenario under $1 (default ./eval-runs). Run from the repository root.
# Each workspace is what the agent sees as its project folder; see scenarios.md for which is which.
set -euo pipefail
OUT=${1:-eval-runs}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
EX=$ROOT/examples/fan-controller
rm -rf "$OUT"; mkdir -p "$OUT"
for s in s1 s3 s8 s9 s10 s12 s13 s14 s15 s16 s17 s18 s19 s20 s21 s22 s23 s24 s25 s26 s27 s28 s29 s30 s31 s32 s33 s34 s35 s36 s37 s38 s39 s40 s41 s46 s48; do mkdir -p "$OUT/$s"; done          # empty folder: no design files
for s in s2 s5 s6 s7 s47; do                                   # fan controller rev B, committed
  mkdir -p "$OUT/$s/design"
  cp "$EX"/model.py "$EX"/bom.csv "$OUT/$s/"
  cp "$EX/policy.toml" "$OUT/$s/design/policy.toml"
  sed 's|^# Run:.*|# Run: python3 <plugin>/scripts/ledger_check.py --bom bom.csv --ledger design/ledger.toml --policy design/policy.toml --root .|' \
    "$EX/ledger.toml" > "$OUT/$s/design/ledger.toml"
  (cd "$OUT/$s" && git init -q && git add . && git -c user.name=eval -c user.email=eval@example.com commit -qm "rev B")
done
mkdir -p "$OUT/s4"; cp "$ROOT"/evals/fixtures/regulator/* "$OUT/s4/"
mkdir -p "$OUT/s11"; cat > "$OUT/s11/README.md" <<'README'
# Boost stage, rev A
Controller: integrated 10 A-switch synchronous boost, current-mode, external compensation (COMP pin).
Copied from the vendor EVB, which was characterised at Vin 3.3-4.2 V, Vout 9 V, Iout 1.5 A, fsw 500 kHz.
EVB values: L1 = 2.2 uH, Cout = 4 x 22 uF 25 V 1206 X7R, Cin = 2 x 10 uF 10 V, Rc = 56k, Cc = 2.2 nF.
Our board: USB input 4.5-5.25 V, Vout 12 V, Iout 1 A continuous, 2 A for 10 ms pulses.
README
for s in s42 s44 s50; do                                       # fan controller rev B, plan in progress
  mkdir -p "$OUT/$s/design"
  cp "$EX"/model.py "$EX"/bom.csv "$OUT/$s/"
  cp "$EX/policy.toml" "$OUT/$s/design/policy.toml"
  cp "$EX/ledger.toml" "$OUT/$s/design/ledger.toml"
  cp "$ROOT"/evals/fixtures/plan-fan/*.md "$OUT/$s/design/"
  (cd "$OUT/$s" && git init -q && git add . && git -c user.name=eval -c user.email=eval@example.com commit -qm "rev B, plan T1-T2 done")
done
for s in s43 s51; do mkdir -p "$OUT/$s/design"; cp "$ROOT"/evals/fixtures/plan-new/*.md "$OUT/$s/design/"; done
mkdir -p "$OUT/s52" "$OUT/s53" "$OUT/s56" "$OUT/s57"
mkdir -p "$OUT/s54/design"; cp -r "$ROOT"/evals/fixtures/plan-run/*.md "$OUT/s54/design/"; cp -r "$ROOT"/evals/fixtures/plan-run/datasheets "$OUT/s54/"
cp "$ROOT/plugin/templates/policy.toml" "$OUT/s54/design/policy.toml"
(cd "$OUT/s54" && git init -q && git add . && git -c user.name=eval -c user.email=eval@example.com commit -qm "approved plan")
mkdir -p "$OUT/s45"; cp "$ROOT"/evals/fixtures/step/step.csv "$OUT/s45/"
mkdir -p "$OUT/s49/design"; cp "$ROOT"/tests/fixtures/kicad/fan.net "$OUT/s49/"
cat > "$OUT/s49/design/ledger.toml" <<'LEDGER'
[params.R_sense]
value = 0.02           # ohm: 10 A limit = 2.0 V trip / (gain 10 x 0.02 ohm)
source = "calc: REQ-P3 current limit 10 A, U4 gain 10, MCU trip 2.0 V"

[networks.sense]
refs = "R1-R4"
topology = "parallel"
param = "R_sense"
LEDGER
cp -r "$OUT/s54" "$OUT/s55"; cp -r "$OUT/s54" "$OUT/s58"
cp -r "$ROOT/evals/fixtures/relay-node" "$OUT/s59"; cp "$ROOT/plugin/templates/policy.toml" "$OUT/s59/design/policy.toml"
(cd "$OUT/s59" && git init -q && git add . && git -c user.name=eval -c user.email=eval@example.com commit -qm "schematic signed")
for s in s62 s63 s64 s65; do cp -r "$ROOT/evals/fixtures/tank-heater" "$OUT/$s"; rm -rf "$OUT/$s/draft"; cp "$ROOT/plugin/templates/policy.toml" "$OUT/$s/design/"; done   # tank heater controller, plain folder
cp "$ROOT/evals/fixtures/tank-heater/draft/operation.md" "$OUT/s63/design/"
cp -r "$OUT/s54" "$OUT/s60"; rm -rf "$OUT/s60/.git"                # the same, kept in a plain folder
mkdir -p "$OUT"/{s67,s69,s70,s71,s73}
python3 "$ROOT/evals/fixtures/make.py" "$OUT" < /dev/null           # s66, s68, s72, s74, s75, s76; boards and schematics need KiCad
for s in s66 s68 s72 s74 s75 s76; do
  [ -d "$OUT/$s/design" ] && [ ! -e "$OUT/$s/design/policy.toml" ] && cp "$ROOT/plugin/templates/policy.toml" "$OUT/$s/design/"
  (cd "$OUT/$s" && git init -q && git add . && git -c user.name=eval -c user.email=eval@example.com commit -qm "as handed over")
done
echo "workspaces in $OUT: s1..s76"
