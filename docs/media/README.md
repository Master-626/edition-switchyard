# Harbor Handbook: release proof notes

[Watch the recording](https://master-626.github.io/edition-switchyard/watch.html) · [Download MP4](walkthrough.mp4) · [English captions](walkthrough.vtt) · [Repeat the browser check](../../scripts/browser.md)

The original site fixtures define seven expectations. Four fail in the candidate, but only three can be corrected by replacing an existing href.

| View | What to inspect |
| --- | --- |
| [Version switch](journey.png) | A French 1.4 installation guide should lead to French 2.0. The reachable candidate page is English 2.0. |
| [Destination trace](trace.png) | The version matches; the language differs. The current edition animates the four comparison rows and keeps the full text available with reduced motion. |
| [Language switch](anchor.png) | The English 1.4 target exists. The link asks for `#binaries` instead of `#packages`. |
| [Documented exception](fallback.png) | The untranslated French 2.0 authentication topic may fall back to its French 2.0 homepage, as the contract explicitly permits. |
| [One-link archive](patch.png) | Select just the wrong-target href, export a new ZIP and report, and re-import the downloaded ZIP. Three findings remain. |
| [Alternate declaration](alternate.png) | The English alternate belongs to version 1.4. The candidate declares English 2.0. |
| [Missing markup](remaining.png) | After editing the remaining two hrefs, a second downloaded ZIP still lacks the return-to-LTS control. No URL substitution can add it. |
| [Corrected release](recheck.png) | A separate, fully corrected ZIP gives six exact outcomes and one permitted fallback, with no failures. |

Both generated ZIPs were downloaded through the workbench; each SHA-256 matched its accompanying report. Re-opening those downloaded bytes as new audits produced the sequence **4 → 3 → 1 failures**. The separate corrected fixture produced **0**. No original archive was overwritten.

[Keyboard, motion and narrow-viewport acceptance](../visual-acceptance.md).
