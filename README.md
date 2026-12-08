# Edition Switchyard

[中文](README.zh-CN.md) · [Watch the release desk](https://master-626.github.io/edition-switchyard/watch.html) · [Visual & keyboard acceptance](docs/visual-acceptance.md) · [Download the wheel](https://github.com/Master-626/edition-switchyard/releases/latest)

[![Edition Switchyard working on the Harbor Handbook](docs/media/cover.png)](https://master-626.github.io/edition-switchyard/watch.html)

**A working link can still take a reader to the wrong manual.** Edition Switchyard compares two built documentation ZIPs against the journeys your release promises. Ask where “switch to 2.0”, “English, same edition” or a language alternate really lands — edition, language, article and section — not just whether the URL exists.

Use it before publishing a multilingual or versioned static documentation site. It provides a local review desk, JSON CLI output, narrowly scoped `href` repairs, and an independently verifiable ZIP/report handoff. **Python 3.11+; no third-party runtime dependencies, account, or network access required.**

### What you provide

| Input | Purpose |
| --- | --- |
| Baseline ZIP | The previously built site, with paths relative to its published mount. |
| Candidate ZIP | The new built site to review. Neither input archive is modified. |
| UTF-8 JSON contract | An independent list of page identities, named navigation controls, expected destinations and optional fallbacks. |

A contract maps each page to its edition, language, topic, mounted URL and exact ZIP member. Journeys identify an existing anchor by its HTML `id`; head alternates use `hreflang`. The [contract guide](docs/architecture.md#contract) includes a minimal example. Use `edition-switchyard fixtures harbor-inputs` to generate a complete working example with `old.zip`, `new.zip`, `corrected.zip` and `contract.json`.

URLs are resolved locally under the contract's HTTP(S) origin and mount. Explicit default ports (`https:443` and `http:80`) identify the same origin as their omitted forms; different schemes, hosts or effective ports do not. Query-dependent routes and credential-bearing links are unsupported. This is a static navigation check, so build your site before importing it.

### A seven-journey release review

The included Harbor Handbook ships two editions in two languages. The candidate has four broken promises among seven checks. One perfectly live link serves the wrong language; another lands in the correct guide but loses its section. A French authentication guide deliberately falls back to its own edition's homepage because its translation does not exist. That is a pass under this contract, not a broken link.

1. **Inspect.** Start the local desk, select a journey and compare its baseline and candidate landing.
2. **Stage repairs.** Select the three unambiguous `href` replacements. Nothing has changed in either input archive.
3. **Export and replay.** Download a new candidate ZIP and its JSON receipt. All three mechanical repairs succeed; a missing “return to LTS” control **still fails**. An omitted button is not safe to invent.
4. **Close the review.** Import the fully corrected example as a separate audit; all seven checks pass. The original four failures and the partial handoff remain available.

### Install and run

Use Python 3.11+ in a new virtual environment. Download the wheel and SHA256SUMS; compare with `sha256sum` or PowerShell `Get-FileHash`. No third-party package or remote crawler is required at runtime.

```sh
python -m venv .venv
# POSIX: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --no-deps --no-index ./edition_switchyard-0.1.0-py3-none-any.whl
edition-switchyard -w reader-workbench demo
edition-switchyard -w reader-workbench serve --port 8769
```

Activate the virtual environment using the command for your shell before installing. From a source checkout, you can use `python -m pip install .` instead of the wheel command. For development and tests, use the setup below.

Open **http://127.0.0.1:8769/**. Bring a ZIP of each built site and an independent release contract (not a link graph guessed from the candidate). The workbench never opens an imported site in your browser or runs its scripts.

Open the journey trace to compare the promised and observed **edition → language → topic → fragment** step by step. Reduced-motion users see the same labeled comparison without the scan animation. You can select a non-first check with Enter and keep your place in the list.

![Inspect a real reader journey](docs/media/journey.png)

### Automate a handoff

```sh
edition-switchyard fixtures harbor-inputs
edition-switchyard -w reader-workbench compare harbor-inputs/old.zip harbor-inputs/new.zip harbor-inputs/contract.json
edition-switchyard -w reader-workbench routes --only repairable
edition-switchyard -w reader-workbench gate
# Exit 3: unresolved promises. Invalid commands or inputs exit 2.
```

Use the returned audit ID in place of AUDIT_ID:

```sh
edition-switchyard -w reader-workbench select AUDIT_ID switch-edition switch-language head-lts-en
edition-switchyard -w reader-workbench export AUDIT_ID reviewed
edition-switchyard -w reader-workbench save AUDIT_ID reviewed zip repaired.zip
edition-switchyard -w reader-workbench save AUDIT_ID reviewed report report.json
edition-switchyard verify-patch harbor-inputs/old.zip harbor-inputs/new.zip harbor-inputs/contract.json repaired.zip report.json
```

Detached verification checks the pair against the original inputs, without trusting a saved session or modifying the site. A valid partial repair is not a release pass; inspect the remaining count. Named exports and the files written by `save` are not overwritten.

### Require a passing handoff in CI

Use the optional `--require-pass` flag when the repaired ZIP must satisfy **every** contracted journey:

```sh
edition-switchyard verify-patch harbor-inputs/old.zip harbor-inputs/new.zip harbor-inputs/contract.json repaired.zip report.json --require-pass
```

This first verifies the original inputs, repaired ZIP and report, then checks the freshly computed remaining count. It does not trust a report's recorded totals. The JSON output is the same with and without the flag; `valid: true` means the handoff is authentic to its supplied inputs and plan, while `counts.remaining` shows whether navigation still needs work.

| Command/result | Exit code |
| --- | --- |
| Successful command, or authentic `verify-patch` without `--require-pass` | `0` |
| `gate` or `verify-patch --require-pass` with unresolved journeys | `3` |
| Invalid arguments, inputs, operation or inconsistent ZIP/report evidence | `2` |

The sample's three mechanical repairs leave one missing switch, so strict verification exits `3`. The default `verify-patch` behavior is unchanged: authentic partial repairs exit `0`. `gate` checks the selected audit's candidate build; exporting a repair does not replace that audit. Import a changed build with `compare` to create a separate review, or use strict detached verification for the exported pair.

### Develop and test

In an activated Python 3.11+ virtual environment, from the repository root:

```sh
python -m pip install --require-hashes -r requirements-build.lock
python -m pip install --no-build-isolation -e ".[dev]"
ruff check .
pytest
python examples/verify_handoff.py
```

The `dev` extra declares pinned pytest and Ruff versions. Install the package before testing: the suite also starts fresh Python processes to exercise the actual CLI and workspace recovery. Once dependencies are installed, the complete pytest suite runs offline with generated fixtures and temporary workspaces; its HTTP tests use loopback only. It requires neither a browser nor media files. The existing `python -m unittest discover -s tests -v` checks remain available after this development setup; pytest additionally runs the parametrized origin regressions.

GitHub Actions runs Ruff, pytest, the legacy unittest checks, a wheel build and the independent HTTP reader probe on Ubuntu/Python 3.11 and Windows/Python 3.12. Linux also retains the separate Chromium route/download and keyboard/responsive/motion checks described in the [browser guide](scripts/browser.md). Ruff checks the whole repository; only the existing compact statement layout (`E701`, `E702`) is exempted to avoid an unrelated formatting rewrite.

For a release from committed Git source, use `python scripts/build_release.py --out new-dist`. The output directory must be empty; the builder packages tracked files, builds the wheel and writes `SHA256SUMS`. See [architecture and rebuild details](docs/architecture.md).

### 中文简介

Edition Switchyard 是一个离线静态文档导航校对工具。输入旧版 ZIP、候选版 ZIP 和独立编写的 JSON 契约，检查版本、语言、文章与段落切换是否符合预期，并导出经过重新校验的有限 `href` 修复。需要 Python 3.11+，运行时无第三方依赖，不修改原始归档。`verify-patch --require-pass` 会在交付证据有效但仍有未通过路径时返回退出码 `3`，适合 CI 门禁；不加参数时仍允许验证部分修复。详见[中文说明](README.zh-CN.md)。

### Evidence and scope

A real [Docusaurus version navigation report](https://github.com/facebook/docusaurus/issues/2302) describes links sending readers of older manuals to the latest edition. [PyData's theme](https://pydata-sphinx-theme.readthedocs.io/en/latest/user_guide/version-dropdown.html) documents an intentional home-page fallback. [lychee](https://lychee.cli.rs/) checks links and [mike](https://github.com/jimporter/mike) deploys versioned documentation; this desk tests a separate editorial promise on an offline build. It does not deploy, crawl live URLs, rate SEO, or certify JavaScript router behavior.

[Contract and architecture](docs/architecture.md) · [Data boundary](SECURITY.md) · [Test the browser](scripts/browser.md). Source includes a generated sample and an independent HTTP reader probe. Development assisted by AI; all release screenshots and video are from running the application. MIT.
