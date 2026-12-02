# Edition Switchyard

[中文](README.zh-CN.md) · [Watch the release desk](https://master-626.github.io/edition-switchyard/watch.html) · [Visual & keyboard acceptance](docs/visual-acceptance.md) · [Download the wheel](https://github.com/Master-626/edition-switchyard/releases/latest)

[![Edition Switchyard working on the Harbor Handbook](docs/media/cover.png)](https://master-626.github.io/edition-switchyard/watch.html)

**A working link can still take a reader to the wrong manual.** Edition Switchyard compares two built documentation ZIPs against the journeys your release promises. Ask where “switch to 2.0”, “English, same edition” or a language alternate really lands — edition, language, article and section — not just whether the URL exists.

### A seven-journey release review

The included Harbor Handbook ships two editions in two languages. The candidate has four broken promises among seven checks. One perfectly live link serves the wrong language; another lands in the correct guide but loses its section. A French authentication guide deliberately falls back to its own edition's homepage because its translation does not exist. That is a pass under this contract, not a broken link.

1. **Inspect.** Start the local desk, select a journey and compare its baseline and candidate landing.
2. **Stage repairs.** Select the three unambiguous `href` replacements. Nothing has changed in either input archive.
3. **Export and replay.** Download a new candidate ZIP and its JSON receipt. All three mechanical repairs succeed; a missing “return to LTS” control **still fails**. An omitted button is not safe to invent.
4. **Close the review.** Import the fully corrected example as a separate audit; all seven checks pass. The original four failures and the partial handoff remain available.

### Install and run

Use Python 3.11+ in a new virtual environment. Download the wheel and SHA256SUMS; compare with `sha256sum` or PowerShell `Get-FileHash`. No third-party package or remote crawler is required at runtime.

```sh
python -m pip install --no-deps --no-index ./edition_switchyard-0.1.0-py3-none-any.whl
edition-switchyard -w reader-workbench demo
edition-switchyard -w reader-workbench serve --port 8769
```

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

### Evidence and scope

A real [Docusaurus version navigation report](https://github.com/facebook/docusaurus/issues/2302) describes links sending readers of older manuals to the latest edition. [PyData's theme](https://pydata-sphinx-theme.readthedocs.io/en/latest/user_guide/version-dropdown.html) documents an intentional home-page fallback. [lychee](https://lychee.cli.rs/) checks links and [mike](https://github.com/jimporter/mike) deploys versioned documentation; this desk tests a separate editorial promise on an offline build. It does not deploy, crawl live URLs, rate SEO, or certify JavaScript router behavior.

[Contract and architecture](docs/architecture.md) · [Data boundary](SECURITY.md) · [Test the browser](scripts/browser.md). Source includes a generated sample and an independent HTTP reader probe. Development assisted by AI; all release screenshots and video are from running the application. MIT.
