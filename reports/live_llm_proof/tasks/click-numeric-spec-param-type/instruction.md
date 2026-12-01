Implement a new numeric‑specification parameter type.

1. **Data class** `NumericSpec` (immutable) with fields:
   - `lower: float | None`
   - `upper: float | None`
   - `lower_inclusive: bool = True`
   - `upper_inclusive: bool = True`
   Provide methods:
   - `contains(value: float) -> bool` – returns whether *value* satisfies the bounds respecting inclusivity.
   - `clamp(value: float) -> float` – returns *value* clamped to the nearest bound when a bound exists; if no bounds, returns *value* unchanged.

2. **ParamType subclass** `NumericSpecParamType` extending `ParamType[NumericSpec]`.
   - Constructor signature `def __init__(self, *, clamp: bool = False) -> None` stores the flag but does **not** affect conversion; the flag is only reflected in `to_info_dict`.
   - `convert(self, value, param, ctx)` must:
     * Accept an existing `NumericSpec` instance and return it unchanged (passthrough for pre‑typed defaults).
     * Accept a string and parse it according to the grammar below, raising `self.fail(msg, param, ctx)` on any mismatch.
   - **Grammar** (case‑sensitive, whitespace trimmed):
     * `N` – a single integer or float (e.g. `5`, `3.14`). Sets both `lower` and `upper` to the parsed number, inclusive.
     * `N-M` or `N~M` – inclusive range where *N* ≤ *M*. Sets `lower=N`, `upper=M`, both inclusive.
     * `>=N` – lower bound inclusive, `upper=None`.
     * `>N` – lower bound exclusive, `upper=None`.
     * `<=N` – upper bound inclusive, `lower=None`.
     * `<N` – upper bound exclusive, `lower=None`.
   - Any other pattern must result in `self.fail("invalid numeric specification: {value!r}", param, ctx)`.
   - Return a `NumericSpec` instance.
   - `get_metavar(self, param)` returns the string `"RANGE"`.
   - `to_info_dict(self)` returns a dict `{"type": "numeric_spec", "clamp": self.clamp}`.

3. **Convenient instance** `NUMSPEC = NumericSpecParamType()` exported from `click.types` and re‑exported in `click.__init__`.

4. **Exports** – add `NumericSpec`, `NumericSpecParamType`, and `NUMSPEC` to the public API in `src/click/__init__.py`.

5. **No heavy imports** – only `re` and `typing` may be imported at module import time.

6. **Tests** – write a pytest module `test_feature_numeric_spec_param_type.py` containing 10‑16 tests that verify:
   - Correct parsing of each grammar form.
   - Proper handling of whitespace.
   - Failure on malformed strings.
   - Passthrough of pre‑typed `NumericSpec` defaults.
   - `contains` and `clamp` behaviours on the returned spec.
   - The `to_info_dict` output includes the `clamp` flag.
   - Exported symbols are accessible via `click.NUMSPEC` and `click.NumericSpec`.
   - The new symbols do not interfere with existing Click tests.

All tests must fail on the original repository state and pass after applying the edits described below.
