import pytest
import click
from click.shell_completion import ShellComplete
from click.testing import CliRunner


def test_decorator_aliases_invoke_command():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["dep", "d"])
    @click.argument("env")
    def deploy(env):
        click.echo(f"deploying:{env}")

    runner = CliRunner()
    for token in ("deploy", "dep", "d"):
        res = runner.invoke(cli, [token, "prod"])
        assert res.exit_code == 0
        assert res.output.strip() == "deploying:prod"


def test_invoked_subcommand_and_info_name_are_canonical():
    seen = {}

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen["group_sub"] = ctx.invoked_subcommand

    @cli.command(aliases=["st"])
    @click.pass_context
    def status(ctx):
        seen["info_name"] = ctx.info_name
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(cli, ["st"])
    assert res.exit_code == 0
    assert seen["group_sub"] == "status"
    assert seen["info_name"] == "status"


def test_add_command_accepts_extra_aliases():
    @click.group()
    def cli():
        pass

    @click.command()
    def build():
        click.echo("built")

    cli.add_command(build, aliases=["b", "compile"])

    runner = CliRunner()
    assert runner.invoke(cli, ["b"]).output.strip() == "built"
    assert runner.invoke(cli, ["compile"]).output.strip() == "built"


def test_group_constructor_registers_command_aliases():
    @click.command(aliases=["rm"])
    def remove():
        click.echo("removed")

    cli = click.Group("cli", commands=[remove])
    runner = CliRunner()
    res = runner.invoke(cli, ["rm"])
    assert res.exit_code == 0
    assert res.output.strip() == "removed"


def test_alias_collision_with_existing_command_raises():
    @click.group()
    def cli():
        pass

    @cli.command()
    def status():
        pass

    with pytest.raises(ValueError):
        @cli.command(aliases=["status"])
        def stats():
            pass


def test_alias_collision_with_existing_alias_raises():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def status():
        pass

    with pytest.raises(ValueError):
        @cli.command(aliases=["s"])
        def start():
            pass


def test_command_name_colliding_with_existing_alias_raises():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["run"])
    def execute():
        pass

    with pytest.raises(ValueError):
        @cli.command()
        def run():
            pass


def test_alias_same_as_canonical_or_empty_raises():
    with pytest.raises(ValueError):
        click.Command("deploy", aliases=[""])
    with pytest.raises(ValueError):
        click.Command("deploy", aliases=["   "])

    cli = click.Group("cli")
    with pytest.raises(ValueError):
        cli.add_command(click.Command("deploy", aliases=["deploy"]))
    with pytest.raises(ValueError):
        cli.add_command(click.Command("build"), aliases=[""])
    with pytest.raises(ValueError):
        cli.add_command(click.Command("build"), aliases=["   "])


def test_help_displays_aliases_inline_without_duplicate_rows():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["dep", "d"])
    def deploy():
        """Deploy the service."""

    @cli.command()
    def lint():
        """Run linters."""

    runner = CliRunner()
    ctx = click.Context(cli)
    assert cli.list_commands(ctx) == ["deploy", "lint"]

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "deploy (dep, d)" in help_res.output
    assert "lint" in help_res.output
    assert "lint (" not in help_res.output


def test_chain_mode_works_with_aliases():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["b"])
    def build():
        click.echo("build")

    @cli.command(aliases=["t"])
    def test():
        click.echo("test")

    runner = CliRunner()
    res = runner.invoke(cli, ["b", "t"])
    assert res.exit_code == 0
    assert res.output.splitlines() == ["build", "test"]


def test_token_normalize_func_applies_to_aliases():
    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["dep"])
    def deploy():
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(cli, ["DEP"])
    assert res.exit_code == 0
    assert res.output.strip() == "ok"


def test_nested_subgroup_aliases():
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["cfg"])
    def config():
        pass

    @config.command(aliases=["ls"])
    def show():
        click.echo("shown")

    runner = CliRunner()
    res = runner.invoke(cli, ["cfg", "ls"])
    assert res.exit_code == 0
    assert res.output.strip() == "shown"


def test_shell_complete_includes_matching_aliases():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["dep", "push"])
    def deploy():
        """Deploy app."""

    @cli.command(aliases=["secret"], hidden=True)
    def internal():
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    items_p = [i.value for i in comp.get_completions([], "pu")]
    assert "push" in items_p

    items_s = [i.value for i in comp.get_completions([], "sec")]
    assert "secret" not in items_s

    # Empty incomplete returns canonical names without flooding with aliases
    items_empty = [i.value for i in comp.get_completions([], "")]
    assert "deploy" in items_empty
    assert "push" not in items_empty


def test_to_info_dict_emits_aliases_only_when_configured():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["d"])
    def deploy():
        pass

    @cli.command()
    def plain():
        pass

    ctx = click.Context(cli)
    info = cli.to_info_dict(ctx)
    assert info["commands"]["deploy"]["aliases"] == ["d"]
    assert "aliases" not in info["commands"]["plain"]
