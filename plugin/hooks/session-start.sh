# SessionStart hook: puts the short starter skill in front of the session. It prints one file of this plugin and does nothing else.
# It loads everywhere, because a new board starts in an empty folder with nothing to detect. The starter says to ignore it
# for work that is not hardware.
echo "<supercircuits>"
echo "You have Supercircuits. This is its starter skill, already loaded; use the Skill tool for the others."
echo
cat "${CLAUDE_PLUGIN_ROOT}/skills/using-supercircuits/SKILL.md"
echo "</supercircuits>"
exit 0
