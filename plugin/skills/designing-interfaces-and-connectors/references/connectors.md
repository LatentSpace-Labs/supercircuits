# Connectors

## Choosing a family
Environment first: sealing (IP rating) and temperature, vibration and shock (positive latch
and secondary lock), mating cycles, then contact current and count, then cost and supply.
Automotive, industrial and military families publish vibration and sealing test levels;
board-to-board and wire-to-board families for benign enclosures often do not.

## Ratings
- Current per contact from the maker's derating curve at the ambient temperature and the
  number of loaded contacts, for the wire gauge used. The headline rating is usually one
  loaded contact at room temperature.
- Paralleled contacts do not share current evenly; size each for the full current unless
  the maker states otherwise.
- Voltage rating and creepage between adjacent pins for the working voltage.
- Plating: gold for low-level signals (fretting under vibration), tin or nickel for power;
  do not mate gold to tin.

## Pin assignment
Power apart from sensitive signals; each signal next to its return; differential pairs on
adjacent pins of a twisted pair; spare pins between groups at different voltages; keying so
it cannot be mated wrong or with a similar connector nearby.

## Mechanics
Strain relief and a fixing to the enclosure so the solder joints do not carry the cable load.
