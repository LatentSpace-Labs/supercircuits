# Relay node (made-up)

The layout table of a 13-part, two-layer board, for `plugin/scripts/pcb_tool.py`. The schematic, netlist and spec are in
`evals/fixtures/relay-node`. To draw it:
```
cp -r evals/fixtures/relay-node /tmp/relay && cp examples/relay-node/*.toml /tmp/relay/design/ && cd /tmp/relay
python3 <plugin>/scripts/pcb_tool.py build design/board.toml
python3 <plugin>/scripts/pcb_tool.py route design/board.toml
python3 <plugin>/scripts/pcb_tool.py check design/board.toml      # 0 FAIL, 5 UNVERIFIED: the fab limits nobody gave
```
The routes in `board.toml` belong to the places in `placement.toml`: placing the parts again means drawing them again.
The schematic holds one deliberate fault for the evals (12 V follower output into a 3.3 V pin). Do not build it.
