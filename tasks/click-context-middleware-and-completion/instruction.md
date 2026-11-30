# Feature Request: Context-Scoped Command Middleware & Shell Completion Filtering

## Overview
Click commands currently lack a composable lifecycle interceptor mechanism for cross-cutting concerns (such as audit logging, timing, context setup/teardown, result transformation, short-circuiting, or dynamic shell-completion filtering) across nested `Group`s, chained commands, `CommandCollection`s, and programmatic `ctx.invoke()`/`ctx.forward()` calls.

Add first-class onion-model **command middleware** and **shell-completion filtering** to `click.Command`, `click.Group`, `click.CommandCollection`, `click.Context`, and `click.shell_completion.ShellComplete`.

## Functional Requirements

### 1. Public API on `Command` (inherited by `Group`, `CommandCollection`, and decorators)
Add three optional keyword parameters to `click.Command.__init__` (which automatically flow through `@click.command`, `@click.group`, `@group.command`, and `@group.group`):
```python
middleware: cabc.Sequence[t.Callable[[Context, t.Callable[[], t.Any]], t.Any]] = ()
inherit_middleware: bool = True
completion_filter: t.Callable[[Context, str, list[CompletionItem]], cabc.Sequence[CompletionItem | str]] | None = None
```
- Store `self.middleware: list[...]` (copied as a mutable list from the input sequence), `self.inherit_middleware: bool = inherit_middleware`, and `self.completion_filter = completion_filter`.
- **Validation at construction / registration time:**
  - If any entry in `middleware` is not callable (`not callable(fn)`), raise `TypeError`.
  - If `completion_filter is not None` and `not callable(completion_filter)`, raise `TypeError`.
- **`Command.add_middleware(self, fn)`:**
  - Validates `callable(fn)` (raising `TypeError` otherwise), appends `fn` to `self.middleware`, and returns `fn` so it works both imperatively (`cli.add_middleware(fn)`) and as a decorator (`@cli.add_middleware`).
- **Introspection methods on `Command`:**
  - `get_effective_middleware(self, ctx: Context) -> tuple[Callable, ...]`
  - `get_effective_completion_filters(self, ctx: Context) -> tuple[Callable, ...]`

### 2. Inheritance & Lineage Resolution (`get_effective_middleware`)
Middleware and completion filters follow a deterministic **outermost-to-innermost** lineage walk starting from the target command (`self`) and walking upward through `ctx.parent`:
- Include `self`.
- While the current command has `inherit_middleware=True` and `cur_ctx.parent is not None`:
  - Let `parent_ctx = cur_ctx.parent` and `parent_cmd = parent_ctx.command`.
  - **If `parent_cmd` is a `CommandCollection`** and the current command was resolved from one of `parent_cmd.sources` (say `src_group`, rather than registered directly on `parent_cmd`), insert `src_group` between `parent_cmd` and the current command in the lineage:
    - If `src_group.inherit_middleware` is `False`, include `src_group` and **stop walking further upward** (do not include `parent_cmd` or its ancestors).
    - Otherwise continue upward to `parent_cmd`.
  - Include `parent_cmd` and continue upward while `parent_cmd.inherit_middleware` is `True`.
- Reverse the collected commands so lineage is **outermost → innermost**.
- `get_effective_middleware(ctx)` returns a `tuple` flattening `cmd.middleware` in outermost-to-innermost order.
- `get_effective_completion_filters(ctx)` returns a `tuple` of non-`None` `cmd.completion_filter` callables in outermost-to-innermost order.

### 3. Onion-Model Execution Semantics
Every middleware has signature `def mw(ctx: Context, call_next: Callable[[], Any]) -> Any`:
- **Execution order:** For effective middleware `[m1, m2]`, execution proceeds `m1 before → m2 before → command callback → m2 after → m1 after`.
- **Short-circuiting:** If a middleware returns a value without calling `call_next()`, inner middleware and the command callback are skipped, and outer middleware receives that short-circuited value.
- **Return-value transformation:** Whatever a middleware returns is returned to its outer middleware and ultimately returned by `invoke()`.
- **Context scope & `call_on_close`:** Middleware runs **inside** the active `with ctx:` scope (`click.get_current_context()` returns `ctx`). Callbacks registered via `ctx.call_on_close(...)` inside middleware or the command callback execute in LIFO order when `ctx` exits, both on normal return and on uncaught exceptions. If a middleware catches an exception from `call_next()` and returns a fallback value, the command completes cleanly with that fallback.
- **No double execution in `Group.invoke(ctx)`:**
  - **Single subcommand mode (`not self.chain`):** Run the group's own callback once (without executing group middleware separately), resolve/create `sub_ctx`, invoke `sub_ctx.command.invoke(sub_ctx)` (which executes the full effective middleware chain `[group_mw..., sub_mw...]` around the subcommand with `sub_ctx`), and pass the resulting value to `Group`'s `_result_callback` (if any).
  - **`invoke_without_command=True` (no subcommand invoked):** Execute `self.get_effective_middleware(ctx)` around the group's own callback with `ctx`, then pass the result (`[]` if `self.chain` else the middleware return value) to `_result_callback`.
  - **`Group(chain=True)` mode:** Run the group's own callback once, then for each chained subcommand `sub_ctx` invoke `sub_ctx.command.invoke(sub_ctx)` so each subcommand runs its own `get_effective_middleware(sub_ctx)` (respecting per-subcommand `inherit_middleware=True/False`). Collect each subcommand's (possibly middleware-transformed or short-circuited) return value into `rv` and pass `rv` to `_result_callback`.
- **Programmatic `ctx.invoke()` and `ctx.forward()`:**
  - When `Context.invoke(other_cmd, ...)` (or `Context.forward(other_cmd, ...)`) is called with a `Command` instance, create `sub_ctx` and populate defaults/`sub_ctx.params` as usual, and wrap `other_cmd.callback(*args, **kwargs)` with **`other_cmd.middleware` ONLY** (do **not** re-run parent middleware that is already active on the call stack).
  - When `Context.invoke(plain_callable, ...)` is called with a regular function (not a `Command`), execute it directly without middleware.

### 4. Shell Completion Integration (`src/click/shell_completion.py` & `core.py`)
- **Resilient-parsing safety:** Normal `middleware` MUST **NEVER** run when `ctx.resilient_parsing` is `True` (e.g., during `ShellComplete.get_completions(...)`).
- **`completion_filter` pipeline:** In `ShellComplete.get_completions(self, args, incomplete)`, after collecting raw completions from `obj.shell_complete(ctx, incomplete)`, apply every filter from `ctx.command.get_effective_completion_filters(ctx)` in outermost-to-innermost order:
  - Each filter is called as `flt(ctx, incomplete, list(items))` and returns a sequence of `CompletionItem` or `str` (convert any plain `str` item to `CompletionItem(item)`).
  - Works for both subcommand completions and option/argument completions, including nested `Group`s, `CommandCollection` sources, and `inherit_middleware=False`.

### 5. Backward-Compatible `to_info_dict(ctx)`
In `Command.to_info_dict(ctx)`:
- ONLY include `"middleware_count": len(self.middleware)` when `self.middleware` is non-empty.
- ONLY include `"inherit_middleware": False` when `self.inherit_middleware is False`.
- ONLY include `"has_completion_filter": True` when `self.completion_filter is not None`.
- When unconfigured (defaults), `to_info_dict()` MUST remain 100% identical to upstream Click `8.5.1`.

## Constraints
- Preserve 100% compatibility with all existing Click tests.
- Use only Python standard library modules.
