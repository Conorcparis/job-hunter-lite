# Skills for your AI

Job Hunter Lite's own writing rules, for the AI app you use (Claude Desktop, Claude Code, or any other).
Each folder holds one skill: a `SKILL.md` with a short YAML header (its name and what it does) and the instructions underneath.

- Claude Code and Claude Desktop can load a folder as a skill (see your app's skills settings).
- Any other AI app can read a `SKILL.md` as plain instructions.
- Connected through Job Hunter Lite's connector, your AI app also gets these rules from the `get_writing_rules` tool.

The facts always come from your master CV. These files are generated from the app's own skills: do not edit them by hand.
