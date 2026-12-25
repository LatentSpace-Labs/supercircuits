# Evaluating the skills

Skills are tested like code (method from obra/superpowers `writing-skills` and Anthropic's
skill-authoring guidance): run each scenario on a fresh agent **without** the plugin, record
what it does (the baseline), then **with** the plugin, and compare against the pass criteria.
A skill change is done when its scenarios pass and no other scenario regresses.

How to run in Claude Code: build the workspaces with `bash evals/setup.sh <dir>`, start a fresh
session in the scenario's workspace (or dispatch a subagent with that folder as its working
directory), paste the scenario prompt, and do not help. Give the agent no pass criteria.
Record which skills it read, the commands it ran and the files it wrote, as well as its reply:
triggering is part of the result. Run with every model the team uses.
Record results in `evals/results/<date>-<model>.md`: scenario, baseline behaviour, with-skill
behaviour, pass/fail, and any new rationalization to add to a red-flags table.

The scripts have unit tests: `python3 -m unittest discover -s scripts/tests`.
