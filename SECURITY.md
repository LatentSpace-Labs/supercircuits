# Security

## Reporting a problem
Use **Report a vulnerability** on the [Security tab](https://github.com/LatentSpace-Labs/supercircuits/security). It is private. If the button is not
there, open an issue that says only that you have found a security problem, without details, and we will arrange a private way to send them.
Fixes go into the newest version only.

A design fault that a checker missed is not a security problem, even a dangerous one. Please report it in public, so that others see it:
[It missed a fault](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=missed-fault.yml).

## What runs on your computer
- **At the start of a session**, `plugin/hooks/session-start.sh` prints one skill file for the agent. It reads nothing else. To stop it, turn the plugin off with `/plugin`.
- **The checkers** read your project and print a result. They use no network.
- **A plan can name commands.** `plan_tool.py` runs the plugin's own checks directly, without a shell. Any other command in a plan runs only after a
  person has seen it and trusted that project folder on that computer (`plan_tool.py trust`). Trust covers the whole folder,
  including commands added later, so read a plan from somebody else before you trust it.
- **KiCad, ngspice and the autorouter** are started if you have them and ask for that step.
- **Names are records, not proofs.** An approval or a waiver holds the name that was typed. The scripts refuse an agent's name, but cannot know who is at
  the keyboard.

The agent itself can do whatever you allow in Claude Code. The scripts do not widen or limit that.
