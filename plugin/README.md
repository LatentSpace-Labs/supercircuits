# Supercircuits

**From first principles to first article.**

Supercircuits is an open-source AI engineering toolkit for electronics, power electronics and embedded hardware design. It guides Claude through engineering decisions and uses Python scripts to check calculations, component ratings and design files.

> **Beta.** Every design needs sign-off from a qualified engineer. The project has yet to validate the workflow on a fabricated board or have its formulas independently reviewed by an engineer. A passing check covers only the inputs and conditions it evaluated. [See the validation record](https://github.com/LatentSpace-Labs/supercircuits/blob/main/VALIDATION.md).

## What you can ask

- “Is 10 µF enough at this output?”
- “Can we replace Q2 with this part?”
- “Design a controller for a 24 V pump.”
- “Why does the MCU reset when the motor starts?”
- “Can we send this revision to the fab?”

For a new design, you choose an approach, approve the design and plan, and decide whether to order hardware. For a calculation or a small change, Claude can focus on the relevant checks.

## What you need

Python 3.11 or later for the checkers. Schematic and board work uses KiCad 8 or later, simulation uses ngspice, and automatic routing uses Java and Freerouting. The plugin installs none of these. The [installation guide](https://github.com/LatentSpace-Labs/supercircuits/blob/main/docs/INSTALL.md) lists what each step needs.

## What runs on your machine

- **At the start of a session**, `hooks/session-start.sh` prints the plugin's starter skill for Claude. It does nothing else.
- **The checkers** in `scripts/` are Python source that Claude runs when a skill calls for one. They read and write files in your project. They use no network, collect no usage data and need no account or key.
- **KiCad, ngspice, a browser for PDF export and Freerouting** are started if you have them and the work needs them.
- **A plan can name commands.** The plugin's own checks run directly. Any other command in a plan runs only after a person has seen it and trusted that project folder on that computer. The record of trust is kept in your user configuration folder.

Claude may search the web for datasheets and parts while it works, with the permissions you give it.

## Learn more

[Try the example](https://github.com/LatentSpace-Labs/supercircuits#try-the-example) · [Engineering workflow](https://github.com/LatentSpace-Labs/supercircuits/blob/main/docs/PROCESS.md) · [Security](https://github.com/LatentSpace-Labs/supercircuits/blob/main/SECURITY.md) · [Report a missed fault](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=missed-fault.yml)

Released under the MIT License. The engineering workflow adapts the structure and some text of Jesse Vincent's [Superpowers](https://github.com/obra/superpowers). See `THIRD_PARTY_NOTICES.md`.
