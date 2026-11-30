import pytest
import click
from click.testing import CliRunner


def test_single_option_in_exclusive_group_succeeds():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, exclusive_group="format")
    @click.option("--yaml", "fmt_yaml", is_flag=True, exclusive_group="format")
    def cli(fmt_json, fmt_yaml):
        click.echo(f"json={fmt_json},yaml={fmt_yaml}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--json"])
    assert res.exit_code == 0
    assert res.output.strip() == "json=True,yaml=False"


def test_neither_option_in_optional_exclusive_group_succeeds():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, exclusive_group="format")
    @click.option("--yaml", "fmt_yaml", is_flag=True, exclusive_group="format")
    def cli(fmt_json, fmt_yaml):
        click.echo(f"json={fmt_json},yaml={fmt_yaml}")

    runner = CliRunner()
    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "json=False,yaml=False"


def test_conflicting_cli_options_raise_usage_error():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, exclusive_group="format")
    @click.option("--yaml", "fmt_yaml", is_flag=True, exclusive_group="format")
    def cli(fmt_json, fmt_yaml):
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(cli, ["--json", "--yaml"])
    assert res.exit_code == 2
    assert "--json" in res.output
    assert "--yaml" in res.output
    assert "format" in res.output


def test_defaults_do_not_trigger_conflict():
    @click.command()
    @click.option("--host", default="localhost", exclusive_group="target")
    @click.option("--socket", "sock", default="/tmp/app.sock", exclusive_group="target")
    def cli(host, sock):
        click.echo(f"{host}|{sock}")

    runner = CliRunner()
    res_none = runner.invoke(cli, [])
    assert res_none.exit_code == 0
    assert res_none.output.strip() == "localhost|/tmp/app.sock"

    res_one = runner.invoke(cli, ["--host", "example.com"])
    assert res_one.exit_code == 0
    assert res_one.output.strip() == "example.com|/tmp/app.sock"

    res_both = runner.invoke(cli, ["--host", "example.com", "--socket", "/run/a.sock"])
    assert res_both.exit_code == 2
    assert "target" in res_both.output


def test_default_map_does_not_trigger_conflict():
    @click.command()
    @click.option("--host", exclusive_group="target")
    @click.option("--socket", "sock", exclusive_group="target")
    def cli(host, sock):
        click.echo(f"{host}|{sock}")

    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["--host", "db.internal"],
        default_map={"sock": "/var/run/db.sock"},
    )
    assert res.exit_code == 0
    assert res.output.strip() == "db.internal|/var/run/db.sock"


def test_envvar_and_cli_conflict_detected():
    @click.command()
    @click.option("--token", envvar="APP_TOKEN", exclusive_group="auth")
    @click.option("--password", exclusive_group="auth")
    def cli(token, password):
        click.echo(f"{token}|{password}")

    runner = CliRunner()
    res_ok = runner.invoke(cli, [], env={"APP_TOKEN": "tok123"})
    assert res_ok.exit_code == 0
    assert res_ok.output.strip() == "tok123|None"

    res_conflict = runner.invoke(cli, ["--password", "pw"], env={"APP_TOKEN": "tok123"})
    assert res_conflict.exit_code == 2
    assert "auth" in res_conflict.output
    assert "--token" in res_conflict.output
    assert "--password" in res_conflict.output


def test_auto_envvar_prefix_conflict_detected():
    @click.command()
    @click.option("--token", exclusive_group="auth")
    @click.option("--key-file", exclusive_group="auth")
    def cli(token, key_file):
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["--key-file", "id.pem"],
        auto_envvar_prefix="MYAPP",
        env={"MYAPP_TOKEN": "secret"},
    )
    assert res.exit_code == 2
    assert "auth" in res.output


def test_independent_exclusive_groups_do_not_interfere():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, exclusive_group="format")
    @click.option("--yaml", "fmt_yaml", is_flag=True, exclusive_group="format")
    @click.option("--quiet", is_flag=True, exclusive_group="verbosity")
    @click.option("--verbose", is_flag=True, exclusive_group="verbosity")
    def cli(fmt_json, fmt_yaml, quiet, verbose):
        click.echo(f"{fmt_json},{fmt_yaml},{quiet},{verbose}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--json", "--verbose"])
    assert res.exit_code == 0
    assert res.output.strip() == "True,False,False,True"


def test_require_exclusive_groups_fails_when_none_supplied():
    @click.command(require_exclusive_groups=["auth"])
    @click.option("--token", exclusive_group="auth")
    @click.option("--password", exclusive_group="auth")
    def cli(token, password):
        click.echo(f"{token}|{password}")

    runner = CliRunner()
    res_missing = runner.invoke(cli, [])
    assert res_missing.exit_code == 2
    assert "auth" in res_missing.output
    assert "--token" in res_missing.output
    assert "--password" in res_missing.output

    res_ok = runner.invoke(cli, ["--token", "abc"])
    assert res_ok.exit_code == 0
    assert res_ok.output.strip() == "abc|None"


def test_require_exclusive_groups_satisfied_by_envvar():
    @click.command(require_exclusive_groups=["auth"])
    @click.option("--token", envvar="AUTH_TOK", exclusive_group="auth")
    @click.option("--password", exclusive_group="auth")
    def cli(token, password):
        click.echo(f"token={token}")

    runner = CliRunner()
    res = runner.invoke(cli, [], env={"AUTH_TOK": "xyz"})
    assert res.exit_code == 0
    assert res.output.strip() == "token=xyz"


def test_multiple_and_count_options_in_exclusive_group():
    @click.command()
    @click.option("-v", "--verbose", count=True, exclusive_group="log")
    @click.option("-q", "--quiet", is_flag=True, exclusive_group="log")
    @click.option("--tag", multiple=True, exclusive_group="filter")
    @click.option("--all-items", is_flag=True, exclusive_group="filter")
    def cli(verbose, quiet, tag, all_items):
        click.echo(f"v={verbose},tags={list(tag)}")

    runner = CliRunner()
    assert runner.invoke(cli, ["-vvv", "--tag", "a", "--tag", "b"]).exit_code == 0
    assert runner.invoke(cli, ["-v", "--quiet"]).exit_code == 2
    assert runner.invoke(cli, ["--tag", "a", "--all-items"]).exit_code == 2


def test_boolean_flag_pair_conflict():
    @click.command()
    @click.option("--cache/--no-cache", default=True, exclusive_group="mode")
    @click.option("--offline", is_flag=True, exclusive_group="mode")
    def cli(cache, offline):
        click.echo(f"{cache},{offline}")

    runner = CliRunner()
    # Passing --offline alone should succeed because --cache comes from default
    assert runner.invoke(cli, ["--offline"]).exit_code == 0
    # Passing --no-cache explicitly with --offline must conflict
    assert runner.invoke(cli, ["--no-cache", "--offline"]).exit_code == 2


def test_validation_errors_on_invalid_definitions():
    with pytest.raises(ValueError):
        click.Option(["--a"], exclusive_group="")
    with pytest.raises(ValueError):
        click.Option(["--a"], exclusive_group="   ")
    with pytest.raises(ValueError):
        click.Option(["--a"], required=True, exclusive_group="grp")
    with pytest.raises(ValueError):
        click.Command("cli", require_exclusive_groups=[""])


def test_help_output_and_to_info_dict():
    @click.command(require_exclusive_groups=["format"])
    @click.option("--json", "fmt_json", is_flag=True, exclusive_group="format", help="JSON output.")
    @click.option("--plain", is_flag=True, help="Plain output.")
    def cli(fmt_json, plain):
        pass

    runner = CliRunner()
    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "mutually exclusive: format" in help_res.output

    ctx = click.Context(cli)
    info = cli.to_info_dict(ctx)
    assert info["require_exclusive_groups"] == ["format"]
    by_name = {p["name"]: p for p in info["params"]}
    assert by_name["fmt_json"]["exclusive_group"] == "format"
    # Backward compatibility: options without exclusive_group must NOT emit the key
    assert "exclusive_group" not in by_name["plain"]


def test_subcommand_exclusive_group_works_independently():
    @click.group()
    def app():
        pass

    @app.command(require_exclusive_groups=["src"])
    @click.option("--file", "file_path", exclusive_group="src")
    @click.option("--url", exclusive_group="src")
    def fetch(file_path, url):
        click.echo(f"{file_path}|{url}")

    runner = CliRunner()
    assert runner.invoke(app, ["fetch"]).exit_code == 2
    assert runner.invoke(app, ["fetch", "--url", "https://x.test"]).exit_code == 0
    assert runner.invoke(app, ["fetch", "--url", "https://x.test", "--file", "a.txt"]).exit_code == 2
