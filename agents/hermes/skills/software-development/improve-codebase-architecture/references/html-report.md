# Architecture Review HTML Report Scaffold

Write a single self-contained HTML file to `/home/aesc/.hermes/cache/scratch/architecture-review-<timestamp>.html`.

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Architecture Review — {{repo_name}}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script type="module">
      import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
      mermaid.initialize({ startOnLoad: true, theme: "neutral", securityLevel: "loose" });
    </script>
    <style>
      .seam { stroke-dasharray: 4 4; }
      .leak { stroke: #dc2626; }
      .deep { background: linear-gradient(135deg, #0f172a, #1e293b); }
    </style>
  </head>
  <body class="bg-stone-50 text-slate-900 font-sans">
    <main class="max-w-5xl mx-auto px-6 py-12 space-y-12">
      <header>
        <h1 class="text-3xl font-bold tracking-tight">Architecture Deepening Survey: {{repo_name}}</h1>
        <p class="text-sm text-slate-600 mt-2">Legend: solid box = module · dashed line = seam · red arrow = leakage · dark box = deepened module</p>
      </header>
      <section id="candidates" class="space-y-10">
        <!-- One <article> per candidate -->
      </section>
      <section id="top-recommendation" class="rounded-xl border-2 border-emerald-600 bg-white p-6 shadow-sm">
        <!-- Top pick and one-sentence why -->
      </section>
    </main>
  </body>
</html>
```

## Candidate Card Requirements
- **Title**: Short action naming the deepening (e.g., `Collapse the Order intake pipeline`).
- **Badges**: Strength (`Strong` = emerald, `Worth exploring` = amber, `Speculative` = slate) + Dependency category (`in-process`, `local-substitutable`, `ports & adapters`, `mock`).
- **Files**: Monospace list (`font-mono text-sm`).
- **Before / After Visual**: Two columns side-by-side (~320px tall). Mix Mermaid (`flowchart LR` / `sequenceDiagram` with `classDef leak stroke:#dc2626`) and custom Tailwind/SVG mass diagrams (interface height vs implementation height) or layered cross-sections.
- **Problem**: One crisp sentence on what hurts.
- **Solution**: One crisp sentence on what changes.
- **Wins**: Bullets ≤ 6 words each using `locality`, `leverage`, `seam`, `interface`.
