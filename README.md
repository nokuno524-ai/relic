# Relic

Relic is a declarative relational layout language that compiles directly into high-quality academic TikZ figures. It focuses on rendering ML/systems architectures with an emphasis on macro-to-micro hierarchies, semantic layouts, and data flow routing.

## Purpose

Designing complex figures manually in GUI tools often results in non-reproducible artifacts, while writing raw TikZ is painful. Relic bridges the gap by providing a concise, readable DSL describing nodes and logical topologies, and handling the geometric alignment autonomously to output compiled LaTeX.

## Architecture & Module Map

- **`src/relic/lexer.py`**: Tokenizes `.relic` DSL files.
- **`src/relic/parser.py`**: Parses tokens into an Abstract Syntax Tree (AST).
- **`src/relic/resolver.py` & `src/relic/rank_resolver.py`**: Evaluates constraints, aligns objects on a virtual canvas based on topological layouts, and resolves cross-references to produce a Flat Intermediate Representation (IR).
- **`src/relic/backends/tikz.py`**: Compiles the resolved IR geometry and primitives into clean LaTeX/TikZ code.
- **`src/relic/router.py`**: Computes smart bus-routing for edges connecting nodes.

## Setup & Installation

Relic requires Python 3.11+.

1. Clone the repository:
   ```bash
   git clone <repo-url> relic
   cd relic
   ```

2. Install the package (with test dependencies):
   ```bash
   pip install -e . pytest pytest-cov
   ```

## Usage

Create a `.relic` file (e.g. `minimal.relic`):

```relic
figure "Transformer" [width: 140mm]:
  Input [box, label: "Input"]
  Encoder [box, label: "Encoder Block"]
  Output [box, label: "Output"]

  Encoder positioned right-of Input [gap: 15mm]
  Output positioned right-of Encoder [gap: 15mm]

  arrow Input -> Encoder
  arrow Encoder -> Output
```

Compile it to TikZ:

```bash
relic compile minimal.relic -o figure.tex
# Or via python:
python -m relic.cli compile minimal.relic -o figure.tex
```

## Running Tests

Relic uses `pytest`. Run tests simply by executing:

```bash
pytest
```
