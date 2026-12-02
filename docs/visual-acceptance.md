# Visual and keyboard acceptance

Tested with a fresh Harbor demo in real Chromium (Chrome 158.0.8127.89). These screenshots are from actual runs, not mockups. [Watch the updated trace at normal motion](watch.html) or [repeat the browser probes](../scripts/browser.md).

## Keyboard: select a non-current proof

The two captures use the same 1280 × 820 viewport, source archives and keys. Tab to **Switch language**, then press **Enter**. The original build selected the right proof but lost focus to the page body. The updated build keeps focus on the selected button; the next Tab moves forward to **Local section** rather than back to **Switch edition**.

| Before: focus lost | After: visible focus stays on Switch language |
| --- | --- |
| [![Original keyboard state](verification/noncurrent-before.png)](verification/noncurrent-before.png) | [![Updated keyboard state](verification/noncurrent-after.png)](verification/noncurrent-after.png) |

A separate keyboard-only run filtered failed checks, opened and closed the trace, selected an href with Space, changed the candidate plan, exported it and downloaded the ZIP with Enter. After export the focus target was the **Candidate recheck** heading. The candidate ZIP’s SHA-256 was `3a50bd5bf5ae95d972993cfd74b7cc4382ba3d8c738b303990b9a5d4bf3c4f50`.

## Motion communicates a comparison, not the result

For the wrong-language fixture, the normal-motion trace highlights **edition → language → topic → section**. Chrome reported four 400 ms animations starting at 0, 240, 480 and 720 ms. The language row shows contract **fr**, baseline **fr**, current **en**, result **Differs**. This row and its text persist after the highlight.

With the browser’s reduced-motion preference enabled, Chrome reported **zero** route-scan animations. A separate run disabled every CSS animation and transition through a browser inspector stylesheet, without changing application markup, data or code. Both runs retained the same four rows and could switch to a different proof with a section mismatch.

[![Static comparison table with reduced motion](verification/trace-reduced-detail.png)](verification/trace-reduced-detail.png)

## Small screens and cover

The desktop viewport was **1440 × 900**. Touch-enabled browser viewports at **390 × 844** and **320 × 680** were tested on the proof, expanded trace and candidate screens. The document and body widths did not exceed the viewport; the tested mismatch remained visible in the narrow layout. These are browser-emulated touch viewports, not physical-device tests.

[Open the 320 px narrow trace](verification/narrow-trace.png). The following thumbnail was rendered by Chrome at exactly **320 × 160**, from the actual **1280 × 640** cover:

[![Edition Switchyard actual 320-pixel thumbnail](verification/cover-320.png)](media/cover.png)
