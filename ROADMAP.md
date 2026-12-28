# Roadmap

In this order. Dates are left out on purpose: two of the steps depend on people and a bench, not on code.

1. **Checks that cannot pass wrongly** (0.30 and 0.31, done). Missing, impossible or unsourced values never pass. Designs that cannot work
   fail before anything is sized. The fabrication files are read, not counted.
2. **Records that stay connected** (0.32, done). Worksheets read shared values from one place, reports know their inputs, approvals know what was
   approved.
3. **Open to engineers** (0.33). This page, the issue forms and the validation page.
4. **A public benchmark** (0.40). Small circuits with a planted fault, a reference calculation and the expected result. The main number is
   how often a faulty design passes, for the model alone, with the skills, and with the skills and checkers. In the same step, a named engineer checks the
   converter and gate drive formulas, and every correction becomes a test.
5. **One real board** (0.50). A low-voltage buck converter, built and measured, with predicted and measured values published side by side.

After that: showing what a change affects, one command for all checkers, and more converter types.

**Not now**: new skills, firmware code, other AI agents. More breadth would make the project look bigger, not more trustworthy.

You can help with 4 and 5: see [CONTRIBUTING.md](CONTRIBUTING.md).
