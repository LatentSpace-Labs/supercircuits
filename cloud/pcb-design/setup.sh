#!/bin/bash
# Setup script of the "PCB design" cloud environment (Claude Code on the web, Ubuntu 24.04, runs as root).
# This file is the source. The environment holds a pasted copy: after a change here, paste it there again.
# Hosts it needs: allowed-domains.txt in this folder, plus the "package managers" option.
set -e
apt-get update -qq
apt-get install -y -qq --no-install-recommends ngspice poppler-utils
python3 -m pip install -q numpy scipy matplotlib
# KiCad 10. If this part fails, the session still starts, without KiCad.
KEY=FDA854F61C4D0D9572BB95E5245D5502FAD7A805
curl -fsS "https://keyserver.ubuntu.com/pks/lookup?op=get&options=mr&search=0x$KEY" \
  -o /etc/apt/keyrings/kicad.asc &&
echo "deb [signed-by=/etc/apt/keyrings/kicad.asc]" \
  "https://ppa.launchpadcontent.net/kicad/kicad-10.0-releases/ubuntu $(. /etc/os-release; echo $VERSION_CODENAME) main" \
  > /etc/apt/sources.list.d/kicad.list &&
apt-get update -qq &&
apt-get install -y -qq --no-install-recommends 'kicad=10.*' kicad-symbols kicad-footprints &&
kicad-cli pcb drc --help > /dev/null ||
  { rm -f /etc/apt/sources.list.d/kicad.list; echo "KiCad 10 not installed"; }
# KiCad copies its library tables to the user's folder only when its window is first opened. Without them, ERC and DRC
# warn about every library symbol and footprint.
CONF="${HOME:-/root}/.config/kicad/10.0" && mkdir -p "$CONF" &&
for T in sym-lib-table fp-lib-table; do
  [ -e "$CONF/$T" ] || cp "/usr/share/kicad/template/$T" "$CONF/" || echo "KiCad library table $T not copied"
done
# Autorouter for pcb_tool.py route. If this part fails, boards can still be placed and checked.
mkdir -p /opt/freerouting && JAR=/opt/freerouting/freerouting.jar
apt-get install -y -qq --no-install-recommends openjdk-25-jre-headless &&
curl -fsSL -o "$JAR" \
  https://repo1.maven.org/maven2/app/freerouting/freerouting/2.6.0/freerouting-2.6.0-executable.jar &&
echo "6d9ade5f0389df9a1f5825e938566d233a79f17e0f8696cb8048cc401cd85088  $JAR" | sha256sum -c - ||
  { rm -f "$JAR"; echo "Freerouting not installed"; }
