---
status: planned
---

# Phase 2 - Dashboard Health column (G/Y/O/R, short header)

## Overview

Collapse the Health column from a full word to a single colored letter and
shorten the header. Depends on phase 1 (needs the `ORANGE` enum for its color
and letter). Context: [`00_start.md`](00_start.md) decision "Column rendering".

## Goals

1. Header `H` instead of `Health`.
2. Cell shows one letter - `G` / `Y` / `O` / `R` - in the status color, instead
   of `GREEN` / `YELLOW` / `ORANGE` / `RED`.

## Plan

Target file: `src/repomgr/renderer.py`.

- Extend `_HEALTH_COLOR` with `HealthStatus.ORANGE: "orange3"` (Rich's named
  `orange3` is a stable 256-color; plain `"orange"` is not a Rich color name -
  verify against `rich.color` at build time and fall back to `"dark_orange"` if
  needed). GREEN/YELLOW/RED unchanged.
- Add a parallel single-source-of-truth letter map:

  ```python
  _HEALTH_LETTER: dict[HealthStatus, str] = {
      HealthStatus.GREEN: "G",
      HealthStatus.YELLOW: "Y",
      HealthStatus.ORANGE: "O",
      HealthStatus.RED: "R",
  }
  ```

- Change `_health_text` to render the letter, not the word:

  ```python
  def _health_text(report: HealthReport) -> Text:
      color = _HEALTH_COLOR.get(report.status, "white")
      letter = _HEALTH_LETTER.get(report.status, "?")
      return Text(letter, style=color)
  ```

- In `render_status`, rename the column header `"Health"` -> `"H"`. Consider
  `justify="center"` on that column so the single glyph is centered; keep it
  minimal if it complicates the table setup.

## Tests

`tests/test_renderer.py`:
- The `render_status` output for a GREEN row contains `G` (in the color-stripped
  test console the letter is bare); a RED row contains `R`; ORANGE -> `O`;
  YELLOW -> `Y`. The tests use `no_color=True`, so assert on the letters.
- The existing assertions that check for `"GREEN"` / `"YELLOW"` / `"RED"`
  substrings in the status table must be updated to the letters (note: several
  live in `test_render_status_all_green` / `_mixed`). Do a targeted search for
  those substrings so none are missed.
- Add an ORANGE row helper (mirroring `_green_row`/`_yellow_row`) and a test that
  its cell renders `O`.

## Out of scope

- The separate `Behind` / `Ahead` yes/no columns stay as they are; this phase
  only touches the Health cell/header.
- Reason footnotes below the table (they already print full text) - unchanged.

## Risks

- Rich color name for orange: `"orange3"` / `"dark_orange"` are valid 256-color
  names; `"orange"` alone is not. Confirm the chosen name renders (a quick
  `Console().print(Text("O", style="orange3"))` or checking `rich.color.ANSI_COLOR_NAMES`)
  before finalizing, to avoid a `ColorParseError` at runtime.

## Done when

- Status table shows an `H` header and single colored `G/Y/O/R` cells.
- `uv run pytest tests/test_renderer.py` green; ruff + pyright clean.
