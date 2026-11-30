# Feature Request: Categorized Help Sections for Options and Subcommands

## Overview
Large CLIs built with Click often accumulate dozens of options and subcommands, making flat `Options:` and `Commands:` help pages hard to scan. Add native support for **help sections** so developers can categorize options and subcommands into clearly titled sections with controllable ordering.

## Functional Requirements

### 1. `help_section: str | None = None` on `Parameter` (and `Option`) & `Command`
- Accept `help_section: str | None = None` on `click.Parameter.__init__` (automatically inherited by `click.Option` and `@click.option(..., help_section="...")`).
- Accept `help_section: str | None = None` on `click.Command.__init__` (automatically inherited by `click.Group`, `@click.command`, `@group.command`, `@group.group`).
- Validation: if `help_section` is passed as an empty or whitespace-only string (e.g. `""` or `"   "`), raise `ValueError`.
- Store as `self.help_section`.

### 2. `section_order: cabc.Sequence[str] | None = None` on `Command` (and `Group`)
- Accept `section_order: cabc.Sequence[str] | None = None` on `click.Command.__init__` (stored as `tuple[str, ...] | None`).
- Reject empty or whitespace-only entries in `section_order` with `ValueError`.

### 3. Option Section Rendering in `Command.format_options(ctx, formatter)`
- Collect all visible non-`Argument` parameter help records (`param.get_help_record(ctx)` returning non-`None`).
- Assign each option to its section: `param.help_section or _("Options")` (so unsectioned options and `--help` go into the default `"Options"` section).
- **Default Ordering (when `self.section_order is None`):**
  - If `"Options"` has at least one visible option, render `"Options"` first, followed by custom sections in order of their **first appearance** among the command's parameters.
  - Note: When NO option specifies `help_section`, output is **byte-for-byte identical** to standard Click!
- **Explicit Ordering (when `self.section_order` is provided):**
  - Render non-empty sections listed in `self.section_order` in that exact order (silently skipping section names with zero visible items or not present).
  - Any remaining non-empty sections not mentioned in `self.section_order` follow afterward (with `"Options"` before any remaining custom sections, then remaining custom sections in first-appearance order).
- **Empty / All-Hidden Suppression:** If every option in a section has `hidden=True`, that section MUST NOT appear in `--help` output at all!

### 4. Subcommand Section Rendering in `Group.format_commands(ctx, formatter)`
- Collect all visible subcommands via `self.list_commands(ctx)` and `self.get_command(ctx, subcommand)` (skipping `None` or `cmd.hidden`).
- Compute `limit` across all visible commands consistently so short help descriptions align cleanly.
- Group each visible subcommand into `cmd.help_section or _("Commands")`.
- Apply the exact same ordering rules:
  - When `self.section_order is None`: render `"Commands"` first (if non-empty), followed by custom command sections in first-appearance order.
  - When `self.section_order` is provided: render matching non-empty sections in `self.section_order` first, followed by any unlisted non-empty sections (`"Commands"` first among unlisted, then remaining in first-appearance order).
- Empty or all-hidden command sections MUST NOT be rendered.
- Works cleanly with `CommandCollection` (since `CommandCollection` subclasses `Group` and inherits `format_commands`).

### 5. Backward-Compatible `to_info_dict()`
- `Parameter.to_info_dict()`: ONLY include `"help_section": self.help_section` when `self.help_section is not None`.
- `Command.to_info_dict(ctx)`:
  - ONLY include `"help_section": self.help_section` when `self.help_section is not None`.
  - ONLY include `"section_order": list(self.section_order)` when `self.section_order is not None`.

## Constraints
- Preserve 100% backward compatibility with all existing Click help formatting and `to_info_dict` tests.
- No external dependencies.
