# Feature Request: Bounded Prompt Retries and Custom Validators

## Overview
In Click's `termui` module, `click.prompt()` and `click.confirm()` currently loop indefinitely on invalid input until EOF or Ctrl-C (`Abort`), and custom validation requires replacing the entire `value_proc` conversion pipeline.

Add bounded retry support (`max_attempts`), a post-conversion `validator` callback on `click.prompt()`, and a structured `PromptAttemptsExceeded` exception class.

## Functional Requirements

### 1. New Exception: `click.PromptAttemptsExceeded`
- Define `class PromptAttemptsExceeded(ClickException)` in `src/click/exceptions.py` and re-export it from `src/click/__init__.py`.
- Inherits `exit_code = 1` from `ClickException`.
- Constructor:
  ```python
  class PromptAttemptsExceeded(ClickException):
      max_attempts: t.Final[int]
      attempts: t.Final[int]

      def __init__(
          self,
          max_attempts: int,
          attempts: int | None = None,
          message: str | None = None,
      ) -> None: ...
  ```
  - Defaults `attempts` to `max_attempts` when omitted.
  - Default message when `message is None`: `"Exceeded maximum prompt attempts ({max_attempts})."`.

### 2. `click.prompt(..., max_attempts: int | None = None, validator: Callable[[Any], Any] | None = None)`
- **Parameter Validation:**
  - If `max_attempts is not None` and `max_attempts < 1`, raise `ValueError`.
- **Custom `validator` Hook:**
  - Invoked **after** `value_proc(value)` succeeds and **before** `confirmation_prompt` (so invalid values are rejected before asking the user to repeat them!).
  - Contract:
    - Receives the converted value (`result`).
    - If `validator(result)` raises `click.UsageError` (including `click.BadParameter`) or `ValueError`:
      - Display `Error: <message>` to `err` stream (when `hide_input=True`, apply `_mask_hidden_input(msg, value)` so secrets are never echoed!).
      - Count this as a failed attempt and re-prompt (or raise `PromptAttemptsExceeded` if attempts reach `max_attempts`).
    - If `validator(result)` returns `None`, keep `result` unchanged.
    - Otherwise, replace `result` with the returned value (enabling normalization such as stripping or lowercasing).
- **Bounded Retries (`max_attempts`):**
  - Track failed attempts (`attempts = 0`). Each of the following increments `attempts` by 1:
    1. Empty input submitted when `default is None` (if `max_attempts` is set, empty input must NOT loop forever without incrementing `attempts`; once `attempts >= max_attempts`, raise `PromptAttemptsExceeded(max_attempts=max_attempts, attempts=attempts)`!).
    2. Type conversion (`value_proc`) raises `UsageError`.
    3. `validator` raises `UsageError` or `ValueError`.
    4. `confirmation_prompt` mismatch (second entry does not match first entry).
  - When a failure happens, display the usual error message (for empty input with `max_attempts` set, print `Error: Value cannot be empty.`), increment `attempts`, and if `max_attempts is not None and attempts >= max_attempts`, raise `PromptAttemptsExceeded(max_attempts=max_attempts, attempts=attempts)`.
  - If the user enters valid input on attempt `<= max_attempts`, return the validated result normally.

### 3. `click.confirm(..., max_attempts: int | None = None)`
- Accept `max_attempts: int | None = None` on `click.confirm()`.
- If `max_attempts is not None and max_attempts < 1`, raise `ValueError`.
- Each unrecognized response (not `y`, `yes`, `n`, `no`, or empty when `default is not None`) prints `Error: invalid input` and increments `attempts`.
- Once `attempts >= max_attempts`, raise `PromptAttemptsExceeded(max_attempts=max_attempts, attempts=attempts)`.
- Works cleanly with `CliRunner.invoke(..., input=...)` so failed prompts inside a Click command exit with code `1` and display the `ClickException` error message cleanly.

## Constraints
- Preserve 100% backward compatibility when `max_attempts=None` and `validator=None`.
- No external dependencies.
