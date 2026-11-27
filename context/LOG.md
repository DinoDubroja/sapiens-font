# Project log

## 27-11-2026 — v3.0.0 baseline

The v3 design is all caps in Regular and Bold. The revision trims protruding strokes on A, B, D, E, F, K, P, R, and Đ, preserves the Croatian crossbar, and adds 80 font units of height to C, Č, and Ć. The 300-unit word space and optional solid spearhead I carry forward from the established design.

The project owner authorized a public repository and the first release. The repository includes the v2.1 OTF masters and specimen template used to rebuild the approved v3 files. The release uses the stable asset name `Sapiens-Font.zip`.

[Build and checks](../BUILD.md) · [Approved release baseline](../fonts)

## 27-11-2026 — Publication and verification

Published [v3.0.0](https://github.com/DinoDubroja/sapiens-font/releases/tag/v3.0.0) as the first and latest release. The README’s download link returned the ZIP without GitHub credentials. Every member matched the approved baseline, and a fresh checkout of the public tag rebuilt the identical archive. An independent read-only recovery check found the design, source inputs, and build instructions in the checkout.

Inkscape rendered the downloaded Regular and Bold fonts with Croatian letters and switched only the I when `ss01` was enabled. In desktop Word 16, the document formatting recorded Set 1 on just the selected I in each weight, retained the Croatian text, and preserved wordmark spacing when the set was enabled and reset. PDF export used a fallback font, leaving the Word glyph appearance unverified.
