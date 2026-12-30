# Supercircuits

**From first principles to first article.**

Supercircuits is an open-source AI engineering toolkit (works as a Claude Code plugin) for electronics, power electronics and embedded hardware design. It guides Claude through engineering decisions and uses Python scripts to check calculations, component ratings and design files. You can run the checks without Claude.

[Try the example](#try-the-example) · [Install](#install) · [Validation](VALIDATION.md) · [Contribute](#help-us-catch-a-missed-fault) · [Roadmap](ROADMAP.md)

> [!IMPORTANT]
> **Beta.** Every design needs sign-off from a qualified engineer. The project has yet to validate the workflow on a fabricated board or have its formulas independently reviewed by an engineer. A passing check covers only the inputs and conditions it evaluated. [See the validation record](VALIDATION.md).

## Try the example

**The model predicts a 10 A current limit. The parts list implies 8 A.** Can you spot the difference?

In this [fictional 24 V fan controller](examples/fan-controller/README.md), the model assumes a 20 mΩ current-sense resistor. The bill of materials (BOM) specifies four 100 mΩ resistors in parallel. That gives 25 mΩ. With the same amplifier gain and trip threshold, the controller would trip at 8 A.

Run the check with Git and Python 3.11 or later. The example needs no AI account, EDA software or extra Python packages.

```bash
git clone https://github.com/LatentSpace-Labs/supercircuits.git
cd supercircuits
python3 plugin/scripts/ledger_check.py --bom examples/fan-controller/bom.csv \
  --ledger examples/fan-controller/ledger.toml \
  --policy examples/fan-controller/policy.toml
```

Expect **2 errors, 4 warnings and exit code 1**. Both errors are deliberate.

| What the checker found | Model | Design records |
|---|---|---|
| Current-sense resistance | 20 mΩ | 25 mΩ from the BOM |
| ADC resolution | 12 bits (4,096 codes) | 14 bits (16,384 codes) in the ledger |

<details>
<summary>Show the checker output (abridged)</summary>

```
$ python3 plugin/scripts/ledger_check.py --bom examples/fan-controller/bom.csv \
      --ledger examples/fan-controller/ledger.toml --policy examples/fan-controller/policy.toml
ERROR  [param] adc_codes: model.py uses 4096, ledger says 16384 (-75.0 %; source: datasheet: EXM3214 (U3), ADC resolution)
ERROR  [network] sense: BOM builds 0.025 ohm from R1,R2,R3,R4, ledger intends 0.02 (R_sense), +25.0 %
...
2 error(s), 4 warning(s)
```

</details>

Compare the [model](examples/fan-controller/model.py), [BOM](examples/fan-controller/bom.csv) and [design ledger](examples/fan-controller/ledger.toml) to trace both errors yourself.

## Install

### Claude Code

Install Python 3.11 or later. With Git available, run these commands inside Claude Code.

```text
/plugin marketplace add LatentSpace-Labs/supercircuits
/plugin install supercircuits@latentspace-hardware
```

Open a design project and try a focused request.

> Review the current limit in this design. Compare the schematic, BOM and model. Show the calculation, cite the source of each input and flag anything you cannot verify. Leave the files unchanged.

### Claude.ai

Download the skills bundle from the [latest release](https://github.com/LatentSpace-Labs/supercircuits/releases/latest). Extract the bundle and upload the individual skill ZIPs you need. This works well for discussing requirements and reviewing exported files.

See the [installation guide](docs/INSTALL.md) for setup without Git, project folders, KiCad, simulation tools and updates.

## What you can ask

| Request | What to expect |
|---|---|
| “Is 10 µF enough at this output?” | A calculation with operating conditions, assumptions and missing data |
| “Can we replace Q2 with this part?” | A list of affected decisions and checks to rerun |
| “Design a controller for a 24 V pump.” | Alternative approaches, a design and plan for approval, then calculations and KiCad files |
| “Why does the MCU reset when the motor starts?” | Competing explanations and measurements to distinguish them |
| “Can we send this revision to the fab?” | A release report with failed checks, missing evidence and decisions for the engineer |

## How it works

For a new design, you choose an approach, approve the design and plan, and decide whether to order hardware. For a calculation or a small change, Claude can focus on the relevant checks.

- **The design ledger** records shared values and their sources. Worksheets can reference ledger entries directly, and scripts compare them with the BOM and models.
- **Engineering checks** evaluate the supplied values against formulas and [project policy](plugin/templates/policy.toml). They cover areas such as converter operating limits, analog error budgets, gate drive, thermal paths and MCU support circuits.
- **Evidence tracking** connects reports to the files and ledger values used to produce them. If a recorded input changes, the report can be flagged as stale.
- **Review and release** bring together findings, approvals, test coverage and fabrication files for the engineer to review.

[Engineering workflow](docs/PROCESS.md) · [All skills](docs/PROCESS.md#skill-reference) · [Command reference](docs/PROCESS.md#commands) · [What runs on your machine](SECURITY.md)

## Where the checks stop

- **Power conversion.** The converter checker covers buck, boost and flyback stages. Phase margin requires a vendor model, simulation or measurement. Other topologies need separate analysis.
- **Embedded systems.** The workflow specifies states, fault responses, timing and registers. Firmware implementation and driver development remain with the developer.
- **PCB layout.** Treat generated placement and routing as a starting point for layout review, especially for fast signals, high currents and high voltages.
- **Engineering judgment.** A cited datasheet can still be misread. Review ratings, operating conditions and assumptions against the original sources. Supercircuits provides no safety or EMC certification.

## Why we built it

Supercircuits began when my father started using Claude for electronics and power systems R&D. He often had to work through several iterations to catch a missed voltage limit, an incorrect current calculation or a design that looked plausible on paper.

I come from software engineering. I wanted to make those mistakes easier to find the next time around. When an engineer catches a fault, can we turn it into a check that anyone can run?

## Help us catch a missed fault

**Electrical engineers can contribute without writing code.** Pick a checker in your field, such as [power converters](plugin/scripts/converter_check.py) or [gate drive](plugin/scripts/gate_drive_check.py). If it passes a design that cannot work, share the smallest example that demonstrates why.

- [Report a missed fault](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=missed-fault.yml) with the inputs, actual result and expected failure.
- [Correct a calculation](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=wrong-calculation.yml) with a derivation, datasheet reference or measurement.
- [Contribute a benchmark](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=benchmark-case.yml) with a known fault that future versions should catch.

Issues are public. Remove confidential information before sharing a design. For security concerns, follow the [private reporting instructions](SECURITY.md).

Changing a skill or checker? Start with the [contribution guide](CONTRIBUTING.md), [evaluation scenarios](evals/scenarios.md) and [test suite](tests/).

## License and credits

Supercircuits is released under the [MIT License](LICENSE). The engineering workflow adapts the structure and some text of Jesse Vincent’s [Superpowers](https://github.com/obra/superpowers). See [third-party notices](THIRD_PARTY_NOTICES.md).
