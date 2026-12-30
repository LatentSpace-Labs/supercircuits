# DFx checklist: fabrication (DFF), assembly (DFA) and test (DFT)

Run with the fab and assembler's own capability sheets; their rules override anything here.

## Fabrication
- [ ] IPC class (2 or 3) and IPC-6012 revision stated in the fab notes
- [ ] Every rule inside the fab's standard capability (trace/space, drill, annular ring,
      aspect ratio); anything at the limit is justified or removed
- [ ] Stackup agreed with the fab (materials, thicknesses, impedance control requests)
- [ ] Finish, copper weights, solder mask and silkscreen colours specified
- [ ] Panelisation agreed with the assembler if used

## Assembly
- [ ] Every part available in the assembler's packaging (reel, tray); moisture-sensitive parts noted
- [ ] Clearances around tall parts for nozzles and inspection; component-to-edge clearance
- [ ] Polarity marks consistent; no parts under connectors that block rework
- [ ] Double-sided assembly only where justified; heavy parts on the top side for reflow
- [ ] BOM, pick-and-place and assembly drawing come from the same revision; DNP parts marked

## Test (DFT)
- [ ] Test strategy chosen with the test engineer: flying probe, fixture ICT, boundary scan
      (JTAG), functional test, or a mix; coverage of the nets the strategy needs
- [ ] Test points meet the CM's rules for size, spacing, edge clearance and side
      (single-sided preferred for fixtures)
- [ ] A test fixture is wanted: `fixture_check.py access` 0 FAIL on this layout. Left for later: each rail and ground has a pad on one side,
      and two holes without copper that do not let the board in turned round
- [ ] Programming and calibration access for production
- [ ] Test-point netlist export (for example IPC-D-356A) provided to the fab or CM
