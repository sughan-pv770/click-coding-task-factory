# Feature Request: First-Class Command Aliases for Click Groups

## Overview
Add native support for **command aliases** in `click.Command` and `click.Group` so CLI authors can declare shorthand names (for example, `deploy` aliased as `dep` and `d`, or `status` aliased as `st`) without writing custom `Group` subclasses.

## Functional Requirements

### 1. Declaring Aliases on `Command` and `Group.add_command`
- Add `aliases: cabc.Sequence[str] = ()` to `click.Command.__init__` (stored as `self.aliases: tuple[str, ...]`).
  - Reject empty or whitespace-only alias strings with `ValueError`.
  - Deduplicate repeated entries while preserving declaration order.
  - Because `Group.command(...)` and `Group.group(...)` forward `**kwargs` to `click.command` / `click.group`, `@cli.command(aliases=["dep", "d"])` and `@cli.group(aliases=["cfg"])` must work automatically.
- Update `Group.add_command(self, cmd: Command, name: str | None = None, aliases: cabc.Sequence[str] | None = None) -> None`:
  - Effective aliases for the registered command are the union (preserving order, deduplicated) of `cmd.aliases` and any extra `aliases` passed to `add_command`.
  - Also register aliases for any commands passed to `Group(..., commands=...)` at construction time.
  - Maintain an internal mapping (`self._alias_map: dict[str, str]`) from alias name → canonical registered command name.

### 2. Collision Detection
When registering a command (via `add_command` or `Group(..., commands=...)`):
- Raise `ValueError` if any alias is empty or whitespace-only.
- Raise `ValueError` if an alias equals the canonical name of the command being registered or collides with any already-registered canonical command name in `self.commands`.
- Raise `ValueError` if an alias is already registered for a different command in `self._alias_map`.
- Raise `ValueError` if a newly registered command's canonical `name` collides with an existing alias in `self._alias_map`.

### 3. Command Lookup, Canonical Resolution & Chain Mode
- `Group.get_command(self, ctx: Context, cmd_name: str) -> Command | None`:
  - Return `self.commands[cmd_name]` if `cmd_name` is a canonical command name.
  - Otherwise, if `cmd_name` is in `self._alias_map`, resolve the canonical name and return `self.commands.get(canonical)`.
- `Group.resolve_command(self, ctx: Context, args: list[str]) -> tuple[str | None, Command | None, list[str]]`:
  - Support `ctx.token_normalize_func` for both canonical command names and aliases!
  - When invoked via an alias (e.g., `cli dep`), return the **canonical** command name (`"deploy"`) as the first element of the tuple so `ctx.invoked_subcommand` and `sub_ctx.info_name` consistently reflect `"deploy"`.
  - Works seamlessly with `Group(chain=True)` (e.g. `cli d st` invokes `deploy` then `status`) and nested subgroups.

### 4. Help Formatting, `list_commands`, `to_info_dict`, and Shell Completion
- `Group.list_commands(ctx)` must return **only canonical command names** (never duplicate aliases as separate top-level rows).
- `Group.format_commands(ctx, formatter)`:
  - For commands that have registered aliases, display them inline next to the canonical name in the form `<canonical> (<alias1>, <alias2>)` (e.g., `deploy (dep, d)`).
  - Commands without aliases must render identically to existing Click behavior!
- `Command.to_info_dict(ctx)`:
  - ONLY include `"aliases": list(self.aliases)` when `self.aliases` is non-empty (preserving 100% compatibility with existing `test_info_dict.py` expectations!).
- Shell completion (`_complete_visible_commands` / `Group.shell_complete(ctx, incomplete)`):
  - Continue completing canonical visible command names starting with `incomplete`.
  - Additionally, when `incomplete` is non-empty and matches the prefix of a registered alias of a non-hidden command, include a `CompletionItem` for that alias (with the target command's short help string) so shell tab-completion completes aliases naturally!

## Constraints
- Preserve 100% backward compatibility with all existing Click commands, groups, `CommandCollection`, and tests.
- No external dependencies.
