# Feature Request: `click.Duration` and `click.DURATION` Parameter Type

## Overview
Click provides built-in parameter types for dates (`DateTime`) and bounded numbers (`IntRange`, `FloatRange`), but lacks a built-in type for parsing human-readable durations such as `30s`, `1h30m`, `500ms`, or `2d 4h 15m`.

Implement a new `Duration` `ParamType` class and a default `DURATION` singleton instance, exported from both `click.types` and top-level `click`.

## Functional Requirements

### 1. Public API & Exports
- Define `class Duration(ParamType[timedelta])` in `src/click/types.py` with `name = "duration"`.
- Define a default singleton `DURATION: t.Final[Duration] = Duration()` in `src/click/types.py`.
- Re-export both `Duration` and `DURATION` in `src/click/__init__.py`.

### 2. Constructor Signature & Parameter Validation
```python
class Duration(ParamType[timedelta]):
    def __init__(
        self,
        min: timedelta | str | None = None,
        max: timedelta | str | None = None,
        clamp: bool = False,
        allow_negative: bool = False,
        default_unit: str | None = None,
    ) -> None: ...
```
- Supported duration units (case-insensitive):
  - `w` — weeks (`7 days`)
  - `d` — days (`86400 seconds`)
  - `h` — hours (`3600 seconds`)
  - `m` — minutes (`60 seconds`)
  - `s` — seconds (`1 second`)
  - `ms` — milliseconds (`0.001 seconds`)
- Validate `default_unit`: if not `None`, normalize case-insensitively and raise `ValueError` if not one of `("w", "d", "h", "m", "s", "ms")`.
- Validate `min` and `max`:
  - May be passed as a `datetime.timedelta`, a valid duration string (parsed using the same parser, allowing negative bounds if `allow_negative=True`), or `None`.
  - Invalid string bounds or unsupported bound types must raise `ValueError`.
  - If both `min` and `max` are set and `min > max`, raise `ValueError`.

### 3. Parsing Grammar & Conversion (`convert(self, value, param, ctx) -> timedelta`)
- If `value` is already a `datetime.timedelta`, keep it and still apply `allow_negative` and `min`/`max`/`clamp` checks!
- If `value` is a `str`:
  - Strip leading/trailing whitespace; empty string fails via `self.fail(...)`.
  - Optional leading sign `+` or `-` (e.g., `"-5m"`, `"+10s"`).
  - If `value` is a bare number (integer or decimal like `"30"` or `"1.5"`):
    - If `default_unit` is configured, interpret it using `default_unit` (e.g., `Duration(default_unit="s")` converts `"30"` → `timedelta(seconds=30)`).
    - If `default_unit is None`, reject via `self.fail(...)`.
  - Otherwise, parse a sequence of one or more `<number><unit>` components separated by optional whitespace (e.g., `"1h30m"`, `"2d 4h 15m 500ms"`, `"1.5h"`, `"0s"`):
    - Case-insensitive units (`"1H30M"`, `"250MS"`).
    - Reject **duplicate units** within the same expression (e.g., `"1h2h"` or `"10s 5s"`) via `self.fail(...)`.
    - Reject any unrecognized unit or trailing garbage (e.g., `"10x"`, `"1h foo"`, `"abc"`) via `self.fail(...)`.
- For non-`str`, non-`timedelta` inputs (e.g. `int` or `object()`), reject via `self.fail(...)`.

### 4. Negativity, Range Bounds & Clamping
- If the resulting `timedelta < timedelta(0)` and `not self.allow_negative`, fail via `self.fail(...)` with a message noting negative durations are not allowed.
- Range checks against `self.min` and `self.max`:
  - If `self.clamp` is `True`: clamp values below `self.min` up to `self.min`, and values above `self.max` down to `self.max` (note: if `allow_negative=False` and value is negative, fail negativity check first rather than silently clamping a disallowed negative duration unless `allow_negative=True`).
  - If `self.clamp` is `False`: raise `BadParameter` via `self.fail(...)` with a clear range error when outside `[min, max]`.

### 5. Introspection & Metavar
- `get_metavar(self, param, ctx)`: returns `"DURATION"` (or standard Click uppercase name).
- `to_info_dict(self)` returns `super().to_info_dict()` extended with `min` (total seconds float or `None`), `max` (total seconds float or `None`), `clamp`, `allow_negative`, and `default_unit` (so keys are `param_type` = `"Duration"`, `name` = `"duration"`, `min`, `max`, `clamp`, `allow_negative`, `default_unit`).

## Constraints
- Use only the Python standard library (`datetime`, `re`, etc.).
- Preserve 100% compatibility with all existing Click tests.
