# "PCB design" cloud environment

Settings for design sessions in Claude Code on the web. These files are the source; the environment holds a pasted
copy and does not read the repository. Change them here first, then paste them again.

| Setting | Value |
|---|---|
| Network access | Limited, with "Allow package managers" ticked |
| Allowed domains | [allowed-domains.txt](allowed-domains.txt), one per line |
| Setup script | [setup.sh](setup.sh), whole file |

## Apply
1. Open the project's settings, **Cloud environment**, select **PCB design**, then the gear beside it.
2. Paste the domains and the script, and save.
3. Start a new session: running sessions keep the old setup. Check it:
   ```
   kicad-cli version                          # 10.x
   ngspice --version
   ls /opt/freerouting/freerouting.jar
   ls ~/.config/kicad/10.0/*-lib-table        # two files; without them ERC warns about every symbol
   ```

## What it installs
| Tool | Used by | If it fails |
|---|---|---|
| ngspice, poppler-utils, numpy, scipy, matplotlib | analysis, datasheet PDFs | the session does not start |
| KiCad 10, symbols, footprints, library tables | `sch_tool.py`, `pcb_tool.py`, ERC, DRC | the session starts; the log says "KiCad 10 not installed" |
| Java 25, Freerouting 2.6.0 (checksum verified) | `pcb_tool.py route` | the session starts; the log says "Freerouting not installed" |

## Domains
- `ppa.launchpadcontent.net` is KiCad's package site for Ubuntu. Ubuntu's own package is KiCad 7, which cannot run
  ERC or DRC from the command line.
- The rest are manufacturers and distributors, for datasheet PDFs. Add the makers your board uses. Web search works
  without this list, but opening a page it finds often does not.
- `epc-co.com` is EPC, for GaN switches: datasheets and SPICE models.
- LCSC (`www.lcsc.com`, `datasheet.lcsc.com`) answers plain downloads and holds datasheets of many makers whose own sites refuse them.
  How to read its pages: `plugin/skills/using-supercircuits/references/environments.md`.
- DigiKey's and Mouser's websites refuse automated visits even when allowed; `api.digikey.com` needs an API key.
- `www.kemet.com` redirects to `www.yageogroup.com`, so only the second is listed.
- `everyspec.com` and `quicksearch.dla.mil` hold the free US military standards (MIL-STD-704, 461, 810 and others).
