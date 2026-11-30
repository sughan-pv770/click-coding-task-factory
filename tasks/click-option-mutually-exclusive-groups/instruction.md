# Feature Request: Mutually Exclusive Option Groups for Click

## Overview
Add first-class support for **mutually exclusive option groups** to `click.Option` and `click.Command` (including `@click.option` and `@click.command` decorators).

Many CLI applications define options where at most one option from a named group may be supplied at invocation time (for example, `--json` vs. `--yaml`, or `--token` vs. `--password`), and optionally require that **at least one** option from that group be explicitly provided.

## Functional Requirements

### 1. `Option(..., exclusive_group: str | None = None)`
- Accept an optional keyword parameter `exclusive_group: str | None = None` on `click.Option.__init__` (which automatically flows through `@click.option(..., exclusive_group=...)`).
- Store the value on `self.exclusive_group`.
- Validation at construction time:
  - If `exclusive_group` is provided as an empty or whitespace-only string (e.g., `""` or `"   "`), raise `ValueError`.
  - If `exclusive_group` is set together with `required=True` on the same option, raise `ValueError` (an option belonging to a mutually exclusive group cannot individually be `required=True`; group-level requirements are expressed via `Command.require_exclusive_groups`).

### 2. `Command(..., require_exclusive_groups: Sequence[str] = ())`
- Accept an optional keyword parameter `require_exclusive_groups: cabc.Sequence[str] = ()` on `click.Command.__init__` (stored as `tuple[str, ...]`, automatically flowing through `@click.command`, `click.Group`, and `@click.group`).
- Empty or whitespace-only group names inside `require_exclusive_groups` must raise `ValueError`.

### 3. Runtime Validation Semantics in `Command.parse_args(ctx, args)`
After parsing all parameters (and **only when `not ctx.resilient_parsing`**):
- Determine which `Option` parameters with a non-`None` `exclusive_group` were **explicitly provided**.
- An option is considered explicitly provided **if and only if** its `ctx.get_parameter_source(param.name)` is one of:
  - `ParameterSource.COMMANDLINE`
  - `ParameterSource.ENVIRONMENT`
  - `ParameterSource.PROMPT`
- Values coming from `ParameterSource.DEFAULT`, `ParameterSource.DEFAULT_MAP`, or `None` (unset) MUST **NOT** count as explicitly provided and MUST **NOT** cause a conflict!
  - Example: If `--json` has `default=False` and `--yaml` has `default=False` in `exclusive_group="format"`, passing only `--json` succeeds (since `--yaml` came from `DEFAULT`), passing neither succeeds, and passing both `--json --yaml` fails!
  - Example: If `--token` is supplied via an environment variable (`envvar="API_TOKEN"` or `auto_envvar_prefix`) and `--password` is supplied on the command line in the same `exclusive_group="auth"`, they **do** conflict and MUST raise `UsageError`!
- **Conflict Error:** If two or more distinct options in the same `exclusive_group` are explicitly provided, raise `click.UsageError` (via `ctx.fail(...)` or `raise UsageError(..., ctx=ctx)`) with exit code `2`. The error message must include:
  - The conflicting options' error hints (e.g. `'--json'` and `'--yaml'`), and
  - The exclusive group name (e.g. `exclusive group 'format'`).
- **Required Group Error:** For each group name listed in `self.require_exclusive_groups`, if **zero** options in that group were explicitly provided, raise `click.UsageError` (exit code `2`) whose message mentions the required group name and lists the available option hints in that group.
- Validation must work seamlessly with boolean flags (`--a/--no-a`), `count=True`, `multiple=True`, `default_map`, `envvar`, `auto_envvar_prefix`, and subcommands inside `Group`.

### 4. Help Output & Introspection (`to_info_dict`)
- **Help Extra:** When `Option.exclusive_group` is set, `Option.get_help_extra(ctx)` must include `"exclusive_group": self.exclusive_group` (add optional key `exclusive_group: str` to `click.types.OptionHelpExtra`), and `Option.get_help_record(ctx)` must include `mutually exclusive: <group>` in its bracketed help extra list (e.g. `[mutually exclusive: format]`, joined with `; ` alongside `default`, `env var`, etc.).
- **Backward-Compatible `to_info_dict()`:**
  - In `Option.to_info_dict()`: ONLY include `"exclusive_group": self.exclusive_group` when `self.exclusive_group is not None` (do NOT add the key for standard options where `exclusive_group` is `None`, preserving 100% compatibility with existing `to_info_dict` schemas).
  - In `Command.to_info_dict(ctx)`: ONLY include `"require_exclusive_groups": list(self.require_exclusive_groups)` when `self.require_exclusive_groups` is non-empty.

## Constraints
- Preserve 100% backward compatibility with all existing Click functionality and tests.
- Do not add any external third-party dependencies.
