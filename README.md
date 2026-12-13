# skills-registry

A tool-agnostic, machine-validated skill registry for cross-agent use.

This repository catalogs reusable prompt-based skills and provides a strict,
machine-readable contract so the catalog can be consumed consistently by
**Codex**, **Antigravity**, **Pi (DeepSeek)**, and **SoloFlow**.

## Directory layout

```
skills-registry/
├── registry.yaml                # machine-readable skill catalog (schema v2)
├── schema/
│   └── registry.schema.json     # JSON Schema for registry.yaml
├── scripts/
│   └── validate_registry.py     # zero-dependency validator
├── tests/
│   └── test_registry.py         # unittest suite for the validator
└── skills/
    ├── code-reviewer/
    │   ├── SKILL.md
    │   └── README.md
    └── hello-world/
        ├── SKILL.md
        └── README.md
```

## registry.yaml (schema v2)

`registry.yaml` is the single source of truth for the catalog. Top-level fields:

- `version`: `2`
- `updated`: last update date
- `skills`: list of skill entries

Each skill entry includes machine-readable fields:

- `name` (kebab-case), `version` (semver), `description`, `author`, `license`
- `tags` (non-empty list)
- `kind`: `local` (bundled in this repo) or `external` (referenced remotely)
- `status`: `verified`, `draft`, `external`, `deprecated`, or `planned`
- `targets`: compatible agents, e.g. `["codex", "antigravity", "pi", "soloflow"]`
- `runtime`: e.g. `prompt-only` or `python>=3.10`
- `inputs`: list of `{name, required, description}`
- `outputs`: list of `{name, description}`
- For `kind: local`: `path`, `entrypoint` (e.g. `SKILL.md`), and `checksum`
  (sha256 hex digest of the local `SKILL.md`)

The 1:1 sync guarantee: every directory under `skills/` is registered in
`registry.yaml`, and every `kind: local` entry has a matching on-disk payload.

## Using skills across agents

Local skills are tool-agnostic and can be installed into any agent's skills
directory by copying or symlinking:

```bash
mkdir -p ~/.agents/skills
ln -s "$(pwd)/skills/code-reviewer" ~/.agents/skills/code-reviewer
ln -s "$(pwd)/skills/hello-world" ~/.agents/skills/hello-world
```

Then invoke the skill by name from Codex, Antigravity, or Pi.

SoloFlow can run a bundled skill directly as a playbook:

```bash
sf playbook run skills/code-reviewer --task "<your-task>"
```

## Validation

Validate the registry and its local skill payloads:

```bash
python3 scripts/validate_registry.py
```

The validator checks the top-level schema, every skill entry, and for each
`kind: local` skill it verifies that `path` and `path/entrypoint` exist on
disk, that `SKILL.md` frontmatter matches `registry.yaml`, that there are no
hardcoded vendor lock-in keys (`provider: anthropic`, `claude-sonnet`,
`depends_on`), and that the `checksum` matches the actual sha256 of `SKILL.md`.

Recompute checksums after editing local `SKILL.md` files:

```bash
python3 scripts/validate_registry.py --update-checksums
```

## Tests

Run the automated test suite:

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```
