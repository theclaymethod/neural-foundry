---
name: geist-factory
description: Design, train, mix and verify contextual OpenType fonts with Geist Factory. Use for inline swatches, keycaps, charts, spoiler covers, CodeShape prose highlighting, WebGPU and WebMCP training, custom bases or learned syntax colors in a single TTF and WOFF2.
---

# Geist Factory

Turn a prompt into examples of the actual text someone will type. For "Make launch notes easier to scan", start with `[Cmd]+[K]`, `#FF4F00`, `[2,4,7,3,9]`, a phrase to mark, and a nearby word that should stay plain.

1. Run `geist-factory --help`. If missing, run `python -m pip install -e .` from the Geist Factory checkout with Python 3.11+ in a virtual environment. Use Sans for prose, Mono for code, or pass an OFL TTF, OTF or WOFF2 path with --base. Keep the original license.
2. Pick built-ins or implement a named plugin using [recipes and CLI](references/recipes-and-cli.md). Choose codeshape for native prose-as-code highlighting, repeated --class labels for learned syntax, or explicit phrases for exact rules. For generalization, train on separate positive and negative text, reserve unseen words, and record classification accuracy separately from shaping parity.
3. Compile one family. For example, run `geist-factory build --base sans --name "Launch Notes" --mix spoilers shortcuts hex sparkline redline neural_slop --words "follow up" leverage`. Read the manifest for the assigned switches and palette indices.
4. Run `geist-factory test`. For a custom mix, also shape its WOFF2 with `geist_factory.shaping.Shaper`. Check positive and negative examples, cursor clusters, priority, malformed inputs and size. See [OpenType limits](references/opentype-gotchas.md).
5. Follow [browser training](references/browser-training.md) to fit inside Chromium using WebGPU, invoke all four WebMCP tools, and verify class colors with the browser and HarfBuzz. Run `geist-factory serve --port 8930` for the built-in mixer. For a custom export, serve the output directory with its generated CSS and an editable textarea using the emitted class. Verify the actual downloaded font in Chromium. Try typing, selection, palette changes and wrapping. Check for font sanitizer errors.
6. Deliver the font files, CSS, manifest, applicable OFL notices and reproducible command. Report the actual byte count and limits. Do not describe spoiler covers as secure redaction.
