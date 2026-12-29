# Heat paths

Contents: from junction to board or case · pads and screws · the wall · the sealed box · heatsinks and fans · sun and altitude · plate cooling ·
life · measuring · how good the numbers are

## Junction to board or case
- RthJC with a clamp or heatsink on the case. RthJB or psi-JB when the heat goes into the board. RthJA is for comparing packages on
  one test board (the datasheet names it: JEDEC 1s or 2s2p); on your board it can be half or double.
- psi-JT is for turning a measured top temperature into a junction temperature. It is not a path.
- Loss depends on temperature: RDS(on) at the hot junction, not at 25 C. Go round twice.
- Thermal vias under a pad: one via of 0.3 mm drill with 25 um copper through 1.6 mm is about 180 K/W; nine in parallel about 20 K/W. They
  only help if the copper on the other side reaches somewhere cooler.
- Copper spreads heat a few centimetres in 35 um. More area beyond that does little.

## Pads and screws
Interface resistance = thickness / (conductivity x area) + contact. Take the maker's curve at your pressure; the headline conductivity
leaves out the contact. An insulated tab saves the pad but not the grease. A pad over a mains part is insulation as well: grade and thickness from
designing-for-high-voltage-and-emc. A tab pressed by a clip, or a screw at its torque, stays; glue and hope do not.

## The wall
Heat enters at a spot and spreads: R = ln(r2 / r1) / (2 pi k t). For 2.5 mm aluminium and a 15 mm spot about 1.1 K/W. The die-cast
alloys conduct about 100 W/mK, sheet 130 to 200, steel 45, stainless 15. The outside above the spot is the hottest place a person can touch.

## The sealed box
All heat leaves through the outside faces. Convection h = C (dT / L)^0.25 with L in metres: C = 1.42 on upright faces (L = height), 1.32 on
the top, 0.59 on the bottom (L = area / perimeter); laminar, in still air at sea level. Radiation adds about 6 to 7 W/m2K on a
painted box, which is **more than half** of the total, and nearly nothing on bare metal. A face against a wall gives off little. Another
hot box beside it takes away radiation and warms the air.
The air inside is hotter than the wall by P / (h x inside area), with h of 5 to 10. `thermal_check.py` does these sums with one wall
temperature: good for small metal boxes. In plastic or stainless boxes the wall is not at one temperature, and hot spots are worse than it says.

## Heatsinks and fans
- A heatsink's K/W holds for its test: fins upright, free air, a given temperature rise, heat spread over the base. Check each.
- Outside a hosed box: closed fins catch dirt, screws need seals, and it is a surface to touch.
- A fan inside a sealed box only stirs: it lowers air to wall, not wall to outside. A fan through the wall ends the IP rating and brings dust and
  a part that wears out. Design for the fan stopping: what happens, and who notices?

## Sun and altitude
Up to about 1000 W/m2 on the side the sun sees, times absorption: near 0.9 for dark paint, 0.2 to 0.4 for clean white. It is often as much as the
electronics give off. White paint radiates as well as black. A shade with an air gap removes most of it.
Convection falls with pressure (about its square root): at 3000 m some 17 % less. Radiation does not change.

## Plate cooling
With a baseplate, the plate's temperature is the ambient. Who guarantees it, at which power, and with what interface? Parts without a path to the
plate heat the air or the potting around them. In vacuum or potting there is no convection: only conduction and radiation.

## Life
Electrolytic capacitors: life doubles roughly every 10 K below the rated temperature (maker's formula first), with the rise from ripple added.
Film and ceramic parts, optocouplers, connectors and relays have limits and ageing too.

## Measuring
Steady state means less than 1 K change in the time constant of the box, often an hour or more. Fine thermocouples, glued, wires along the
surface. Infrared needs a surface of known emissivity: tape or paint on shiny metal. Record ambient beside the box, position and finish. On mains
parts the thermocouple is live: isolated logger, power off when touching. Compare with the prediction before looking for reasons.

## How good the numbers are
Hand calculation of a small box: 10 to 20 % of the rise. Contact resistance: a factor of two if nobody measured it. Loss: as good as its
worksheet. So 60 K of rise is +/-10 K, and a margin of 5 K says nothing.
