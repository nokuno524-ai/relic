# Relic Roadmap & Future Steps

Based on the current state of the repository and the Gemini 3.1 Pro Expert Review, here are the prioritized recommended next steps.

## Value-to-Effort Ranking

### Priority 1: Advanced ML Primitives (Tensors & Stacks)
- Add 3D representation via custom TikZ `\pic` or `3d` library cuboid for `tensor3d` types.
- Support container replication via `stack-count` (a loop in TikZ) and `stack-offset` with decreasing opacity.
*Effort: Medium, Value: High (Crucial for ML architecture representations)*

### Priority 2: Macro-to-Micro Callouts
- Enhance `callout` primitives with dashed, gray transparent trapezoids connecting a source corner to a target bounding box.
- Handle callouts natively in the rank-resolver as rank-breakers.
*Effort: Low-Medium, Value: High (Visual hierarchy)*

### Priority 3: Bus Routing & Edge Bundling
- Add a central "trunk" coordinate for a bus. Nodes (like Q, K, V in attention) route orthogonally to the trunk, merge, and output a single thick arrow.
- Support `arrow [route: bundled-orthogonal]`.
*Effort: High, Value: Medium-High (Removes clutter in dense graphs)*

### Priority 4: Aesthetics & Micro-Typography
- Add modern standard defaults: corner radii (3pt), sffamily fonts.
- Add blur drop shadows (`drop shadow={opacity=0.15}`).
- Extend syntax for specific anchors (`arrow A.south -> B.north`).
*Effort: Low, Value: Medium (Polishes output quality instantly)*

## Architecture Refinements
- The fallback resolver `_LegacyResolver` should be phased out entirely when `RankResolver` reaches 100% maturity, or its test suite should be rigorously expanded to match `RankResolver`.
- Type-checking is solid with Mypy, but could enforce strict typing across the board (`--strict`).

## Agent-First Prompt Safety Net
Design the DSL and constraints to be forgiving for an LLM:
- Automatically deduce `arrow A -> B` routes based on rank positions.
- Default to `[fill: theme-color]` semantics rather than hex codes for better theming.
- Provide descriptive compilation errors guiding the user (e.g., `ResolveError: Node 'PosEnc' not found. Did you mean 'PosEncEnc'?`).
