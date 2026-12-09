# blog-figures

An agent skill that designs and builds the figures for a finished technical
article: stills, animated scenes, interactive components, and an optional
generative banner. It writes an asset manifest that the
[`blog-handoff`](../blog-handoff/) skill packages for publication. Agent
instructions are in [`SKILL.md`](./SKILL.md).

## Install

From your project directory:

```bash
/path/to/aieng-skills/install.sh blog-figures
```

The installer runs `uv sync`, installs and builds the browser layer when Node is
available, and runs `blog-figures doctor`.

## Use

```bash
blog-figures validate figures.yaml
blog-figures build --strict figures.yaml
blog-handoff package output/asset-manifest.json --profile vector-wordpress
```

`build` writes `output/`: one folder per figure, the banner, QA reports and
contact sheets, and `output/asset-manifest.json`.

## Commands

| Command | Purpose |
| --- | --- |
| `blog-figures doctor` | check Python, Node, Playwright, Chromium, the kit bundles, and fonts |
| `blog-figures inspect [spec]` | print the vocabulary a spec may use |
| `blog-figures plan --manuscript M --out S` | scaffold a spec from manuscript markers |
| `blog-figures validate S` | run the blocking spec checks |
| `blog-figures build [--strict] S` | render, write the manifest, and run QA |
| `blog-figures render-qa S` | rebuild the contact sheet and QA report |

## Tests

```bash
uv run pytest tests -q
```
