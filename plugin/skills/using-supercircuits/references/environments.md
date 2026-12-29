# Environments and tools

## Claude Code (recommended for real design work)
- The design lives in one folder per board: KiCad/Altium sources, `design/`, `analysis/`, `test/`. Git is not needed:
  `rev_tool.py` keeps revisions as folders (`revisions.md`).
- The plugin's SessionStart hook loads the starter in every session (turn the plugin off in
  a project that is not hardware).
- Scripts run locally: `python3 <plugin>/scripts/ledger_check.py ...` (Python 3.11+, no packages).
- `kicad-cli` runs ERC, DRC and exports directly; no MCP is needed for those. ERC and DRC need
  KiCad 8 or newer: KiCad 6 and 7 only export. Check with `kicad-cli version` before relying on it.
- `pcb_tool.py` draws and checks boards with KiCad's own Python, which it looks for in the usual places
  (`KICAD_PYTHON`, `KICAD_CLI` override). Its `route` also needs Freerouting and Java (`FREEROUTING_JAR`): [installation guide](https://github.com/LatentSpace-Labs/supercircuits/blob/main/docs/INSTALL.md).
- Shared calculators: `python3 <plugin>/scripts/hwcalc.py` (SI-prefix input; parallel, divider
  with worst-case tolerance, LC and RC, ringing L/C from a frequency shift and a snubber start,
  Tj and the RthJA it allows, overshoot/zeta/phase margin, IPC-2221 first-pass trace width).
  Use it instead of re-deriving a standard relation in chat; each function has a hand-checked test.

- A cloud session's own disk is temporary: `revisions.md`, "Where the files survive".

## Web access: three separate routes
| Route | What limits it | Use for |
|---|---|---|
| WebSearch | nothing in the environment's site list, so it finds pages that you then cannot open | finding parts, datasheets, application notes, standards |
| WebFetch | the site itself, and in a cloud environment often the list of allowed sites too | reading a page or PDF as a summary; screening parts |
| Direct download | the cloud environment's list of allowed sites, and the site's own bot rules | the PDF itself, for final ratings and page numbers |

Before telling the user that a source is blocked, try all three and say which failed and why:
- **Refused by the environment** (the proxy says the host is not allowed): recommend adding that
  exact host, with what it is needed for.
- **Refused by the site** (403, captcha, dropped connection): allowing the host does not help. Use
  WebFetch, a parts tool or API key, another maker, or ask for the PDF.

**LCSC route** for datasheets, package and stock when the maker's or distributor's site refuses (hosts `www.lcsc.com`, `datasheet.lcsc.com`):
1. Find the LCSC number with WebSearch: "LCSC <full part number>". It looks like C123456. LCSC's own search page needs a browser.
2. Download the page https://www.lcsc.com/product-detail/C123456.html as it is, not as a summary. It holds the data as JSON. In the block with your `productCode`,
   read `productModel`, `encapStandard` (package), `stockNumber`, `productCycle` and `pdfUrl`. The other `stockNumber`s are similar parts, and
   other PDF links are certificates. A wrong number still answers 200, with the title "Page Not Found".
3. Download `pdfUrl`, and check in the PDF that it is your part. LCSC's copy can be an older revision or in Chinese: record the revision you
   read, and compare it with the maker's current one before release.
LCSC is one distributor: its stock does not meet a policy that asks for several.

Neither is a reason to stop the plan: hold the tasks that need that source and go on. **Two tries per document**, then record
"listing values, to be read". Government standards: `../../brainstorming-hardware/references/standards.md`.

## Getting design data out of the EDA tool
| Tool | Netlist / BOM | Then |
|---|---|---|
| KiCad 6-10 | `kicad-cli sch export netlist --format kicadsexpr -o board.net board.kicad_sch`; ERC `kicad-cli sch erc --severity-error --exit-code-violations`; DRC `kicad-cli pcb drc --schematic-parity --exit-code-violations` (both KiCad 8 or newer) | `kicad_netlist.py board.net check`, `... bom -o bom.csv`, `... nets -o nets.json` |
| KiCad 5 | Eeschema "Generate Netlist" (KiCad format .net) | same script |
| OrCAD Capture | Tools > Bill of Materials (CSV with Reference, Value and an MPN property column); a netlist in a text format | `ledger_check.py` on the BOM CSV directly; review nets from the exported netlist by hand until an adapter exists |
| Altium | BOM CSV export with Designator, Comment/Value, Manufacturer Part Number | `ledger_check.py` reads those column names |

Put an MPN field on every bought part in the library (KiCad field name `MPN`) so the exported
BOM can be checked; `kicad_netlist.py check` lists parts without one. Third-party KiCad analysis
toolkits (for example the MIT-licensed kicad-happy) can add deeper checks; trial one on a
finished board before relying on it, and never report a check a tool did not run.
- Subagents: running-plans-with-subagents for plan tasks, running-design-reviews for independent
  reviews. Subagents cannot start subagents, so the main session dispatches both.

## claude.ai chat / projects
- Upload each `skills/<name>/` folder as a skill. Only `name` and `description` frontmatter are used.
- No hook: the starter skill triggers from its description. Start design chats with "use supercircuits".
- The code sandbox can run the scripts on uploaded files (BOM CSV, ledger, models) and return
  updated files. Keep the files in a project so later chats start from them, not from memory.
- Good for spec interviews, architecture trade studies, part research and reviews of exported PDFs/netlists.

## MCP servers (use when connected; never claim a check a tool did not run)
| Need | Candidates (community unless noted; trial before adopting) |
|---|---|
| Parts, lifecycle, stock | Partuno (DigiKey + Mouser), Nexar/Octopart MCP, parts-mcp, jlcpcb-search-mcp |
| SPICE | ltspice-mcp (LTspice or ngspice), spicelib-mcp, SPICEBridge, mcltspice |
| KiCad | mcp-server-kicad, kicad-mcp-pro, KiCAD-MCP-Server; or plain kicad-cli |
| Cloud EDA | Flux MCP (official), Altium MCP |
| Lab | Keysight instrument-control MCP (official), lecroy-mcp, SCPI/USBTMC MCPs, PyVISA scripts |

When a needed tool is missing, do the step by hand where possible and mark the result
"unverified: <which tool would verify it>".
