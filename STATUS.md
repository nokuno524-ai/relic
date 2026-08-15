# Relic Project Status

## Overview
Relic is a layout compiler that translates a declarative `.relic` DSL into TikZ code.
It models visual constraints and data flow routing, targeting academic ML/paper diagrams.

## Current Health
- Test suite: `pytest` passes with 118 tests. The core AST/Parser/Lexer is solid.
- Test time: ~0.5s locally.
- Type hints: `mypy` spots ~14 typing errors, mainly around dictionary typings, missing imports (`ArrowObject`), and some type mismatches.
- Coverage: Overall ~73%. `rank_resolver.py` is 79%, `resolver.py` is 11%, and `backends/tikz.py` is 82%.

## Top Issues Ranked By Severity
1. **Typing Error in TikZ Backend**: `ArrowObject` is not imported in `src/relic/backends/tikz.py`.
2. **mypy Failures**: Incompatible types in parsing and constraint resolution (e.g., `dict[str, bool]` instead of `dict[str, str | float]`).
3. **Low Coverage on the fallback resolver**: `src/relic/resolver.py` has 11% coverage because `rank_resolver` works.
4. **Missing README**: No documentation on the installation, execution, architecture, or features of Relic.
