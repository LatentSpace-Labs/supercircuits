# Compliance and safety checklist

The spec names the markets and standards. This checklist makes sure the design carries
them; it does not replace the standard or an accredited lab.

- [ ] Applicable standards listed in design.md with edition (EMC, safety, laser, medical, radio)
- [ ] Creepage and clearance for each voltage pair, from the applicable safety standard
      (for IT/AV equipment, IEC 62368-1), pollution degree and material group; slots where needed
- [ ] Isolation barriers: parts rated (working and test voltage), and the layout keeps the barrier clear
- [ ] Protective earth and fusing per the safety standard
- [ ] EMC: emc-by-design rules reviewed at schematic and layout; filtering at every cable entry
- [ ] ESD and surge immunity levels from the spec met by the protection parts;
      `protection_check.py design/protection.toml` shows 0 FAIL (designing-input-protection)
- [ ] Laser products: interlocks, emission indicators and the required safety class behaviour in the spec
- [ ] RoHS/REACH declarations collected per part; expiry dates tracked
- [ ] `hv_emc_check.py design/hv-emc.toml` shows 0 FAIL; every UNVERIFIED row named in the review
      (designing-for-high-voltage-and-emc)
- [ ] Pre-compliance scan planned before the formal lab booking
