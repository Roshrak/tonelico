# UI Prototype (Multi-Variant Route with Floating Switcher)

Use when the question is **what a page or flow should look like**.

## Sub-Shapes
- **Sub-shape A (Preferred — Existing Route):** Mount `VariantA`, `VariantB`, `VariantC` inside the real existing page, sharing its real data, header, and sidebar so variants are judged in realistic density.
- **Sub-shape B (Last Resort — New Route):** Mount on `/prototype/<name>` following the project's router conventions.

## Rules
1. **Default to 3 structurally distinct variants** (different layout, hierarchy, and primary affordance — never just color tweaks).
2. **Floating Bottom Switcher Bar:**
   - Fixed bottom-center pill displaying `←`, current variant key + label (`B — Sidebar Layout`), and `→`.
   - Updates `?variant=` URL search param and supports `←` / `→` arrow keys (ignored when `<input>` / `<textarea>` is focused).
   - Hidden when `NODE_ENV === 'production'`.
3. **Cleanup:** Fold the winning variant (or hybrid) into production code and archive the full multi-variant prototype on a `prototype/<slug>` branch.
