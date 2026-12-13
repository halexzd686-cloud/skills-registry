# code-reviewer

**Version**: 1.0.0
**Author**: SoloFlow
**License**: MIT
**Tags**: coding, review, quality

## Description

按专业标准审查代码变更，关注正确性、安全性、可维护性和性能

## Usage

This skill is tool-agnostic and works with any agent that supports prompt-based skills.

### Codex / Antigravity / Pi

Copy or symlink the skill into your agent skills directory:

```bash
mkdir -p ~/.agents/skills
ln -s "$(pwd)/skills/code-reviewer" ~/.agents/skills/code-reviewer
```

Then invoke `code-reviewer` and provide the diff or code change you want reviewed.

### SoloFlow

Run the skill via SoloFlow playbooks:

```bash
sf playbook run skills/code-reviewer --task "<your-code-review-task>"
```
