import pytest
import click
from click.testing import CliRunner


def test_options_grouped_into_named_sections():
    @click.command()
    @click.option("--token", help="API token.", help_section="Authentication")
    @click.option("--user", help="Username.", help_section="Authentication")
    @click.option("--format", "fmt", help="Output format.", help_section="Output")
    @click.option("--verbose", is_flag=True, help="Verbose logging.")
    def cli(token, user, fmt, verbose):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    out = res.output
    assert "Options:" in out
    assert "Authentication:" in out
    assert "Output:" in out
    # Default order: Options first, then Authentication, then Output
    assert out.index("Options:") < out.index("Authentication:") < out.index("Output:")
    assert out.index("--verbose") < out.index("Authentication:")
    assert out.index("Authentication:") < out.index("--token") < out.index("Output:")
    assert out.index("Output:") < out.index("--format")


def test_option_section_order_overrides_default_order():
    @click.command(section_order=["Output", "Authentication", "Options"])
    @click.option("--token", help="API token.", help_section="Authentication")
    @click.option("--format", "fmt", help="Format.", help_section="Output")
    @click.option("--debug", is_flag=True, help="Debug mode.")
    def cli(token, fmt, debug):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    out = res.output
    assert out.index("Output:") < out.index("Authentication:") < out.index("Options:")


def test_unlisted_sections_follow_explicit_section_order():
    @click.command(section_order=["Network"])
    @click.option("--token", help="Token.", help_section="Auth")
    @click.option("--proxy", help="Proxy.", help_section="Network")
    @click.option("--verbose", is_flag=True, help="Verbose.")
    def cli(token, proxy, verbose):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    out = res.output
    # Network (explicit) -> Options (default unlisted) -> Auth (remaining unlisted)
    assert out.index("Network:") < out.index("Options:") < out.index("Auth:")


def test_all_hidden_option_section_is_suppressed():
    @click.command(section_order=["Internal", "Options"])
    @click.option("--secret", hidden=True, help="Hidden.", help_section="Internal")
    @click.option("--name", help="Name.")
    def cli(secret, name):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Internal:" not in res.output
    assert "Options:" in res.output


def test_empty_or_unknown_section_order_entries_skipped():
    @click.command(section_order=["NonExistent", "Auth"])
    @click.option("--key", help="Key.", help_section="Auth")
    def cli(key):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "NonExistent:" not in res.output
    assert "Auth:" in res.output


def test_group_commands_grouped_into_named_sections():
    @click.group()
    def cli():
        pass

    @cli.command(help_section="Database")
    def migrate():
        """Run DB migrations."""

    @cli.command(help_section="Database")
    def seed():
        """Seed sample data."""

    @cli.command(help_section="Deployment")
    def release():
        """Ship a release."""

    @cli.command()
    def status():
        """Show app status."""

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    out = res.output
    assert "Commands:" in out
    assert "Database:" in out
    assert "Deployment:" in out
    assert out.index("Commands:") < out.index("Database:") < out.index("Deployment:")
    assert out.index("Database:") < out.index("migrate") < out.index("Deployment:")
    assert out.index("Deployment:") < out.index("release")


def test_group_command_section_order():
    @click.group(section_order=["Deployment", "Database", "Commands"])
    def cli():
        pass

    @cli.command(help_section="Database")
    def migrate():
        pass

    @cli.command(help_section="Deployment")
    def deploy():
        pass

    @cli.command()
    def info():
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    out = res.output
    assert out.index("Deployment:") < out.index("Database:") < out.index("Commands:")


def test_all_hidden_command_section_is_suppressed():
    @click.group()
    def cli():
        pass

    @cli.command(help_section="Admin", hidden=True)
    def nuke():
        pass

    @cli.command()
    def status():
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Admin:" not in res.output
    assert "Commands:" in res.output


def test_command_collection_preserves_command_sections():
    @click.group()
    def g1():
        pass

    @g1.command(help_section="Storage")
    def upload():
        """Upload files."""

    @click.group()
    def g2():
        pass

    @g2.command()
    def ping():
        """Health check."""

    combined = click.CommandCollection(sources=[g1, g2])
    runner = CliRunner()
    res = runner.invoke(combined, ["--help"])
    assert res.exit_code == 0
    assert "Storage:" in res.output
    assert "Commands:" in res.output


def test_invalid_help_section_and_section_order_raise():
    with pytest.raises(ValueError):
        click.Option(["--a"], help_section="")
    with pytest.raises(ValueError):
        click.Option(["--a"], help_section="   ")
    with pytest.raises(ValueError):
        click.Command("cli", help_section="")
    with pytest.raises(ValueError):
        click.Command("cli", section_order=["Auth", ""])
    with pytest.raises(ValueError):
        click.Command("cli", section_order=["   "])


def test_to_info_dict_exposes_sections_conditionally():
    @click.command(help_section="Ops", section_order=["Auth", "Options"])
    @click.option("--token", help_section="Auth")
    @click.option("--plain")
    def cli(token, plain):
        pass

    ctx = click.Context(cli)
    info = cli.to_info_dict(ctx)
    assert info["help_section"] == "Ops"
    assert info["section_order"] == ["Auth", "Options"]
    by_name = {p["name"]: p for p in info["params"]}
    assert by_name["token"]["help_section"] == "Auth"
    assert "help_section" not in by_name["plain"]


def test_command_without_sections_preserves_standard_layout():
    @click.command()
    @click.option("--count", default=1, help="Number of greetings.")
    def hello(count):
        pass

    assert hello.help_section is None
    assert hello.section_order is None
    assert hello.params[0].help_section is None
    runner = CliRunner()
    res = runner.invoke(hello, ["--help"])
    assert res.exit_code == 0
    assert "Options:" in res.output
    ctx = click.Context(hello)
    info = hello.to_info_dict(ctx)
    assert "help_section" not in info
    assert "section_order" not in info
