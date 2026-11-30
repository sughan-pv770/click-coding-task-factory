import pytest
import click
from click.testing import CliRunner


def test_prompt_attempts_exceeded_exception_class():
    assert hasattr(click, "PromptAttemptsExceeded")
    exc = click.PromptAttemptsExceeded(max_attempts=3)
    assert isinstance(exc, click.ClickException)
    assert exc.exit_code == 1
    assert exc.max_attempts == 3
    assert exc.attempts == 3
    assert "3" in str(exc)


def test_prompt_max_attempts_succeeds_before_limit():
    @click.command()
    def cli():
        val = click.prompt("Port", type=int, max_attempts=3)
        click.echo(f"port={val}")

    runner = CliRunner()
    res = runner.invoke(cli, input="abc\nxyz\n8080\n")
    assert res.exit_code == 0
    assert "port=8080" in res.output


def test_prompt_max_attempts_raises_on_type_errors():
    @click.command()
    def cli():
        val = click.prompt("Port", type=int, max_attempts=2)
        click.echo(f"port={val}")

    runner = CliRunner()
    res = runner.invoke(cli, input="bad1\nbad2\n9000\n")
    assert res.exit_code == 1
    assert "2" in res.output
    assert "port=9000" not in res.output


def test_prompt_max_attempts_counts_empty_input():
    @click.command()
    def cli():
        val = click.prompt("Name", max_attempts=2)
        click.echo(val)

    runner = CliRunner()
    res = runner.invoke(cli, input="\n\nAlice\n")
    assert res.exit_code == 1
    assert "empty" in res.output.lower()
    assert "Alice" not in res.output


def test_prompt_validator_accepts_and_transforms_value():
    def normalize_email(val: str) -> str:
        cleaned = val.strip().lower()
        if "@" not in cleaned:
            raise ValueError("Must be a valid email address.")
        return cleaned

    @click.command()
    def cli():
        email = click.prompt("Email", validator=normalize_email, max_attempts=3)
        click.echo(f"email={email}")

    runner = CliRunner()
    res = runner.invoke(cli, input="not-an-email\n  Alice@Example.COM  \n")
    assert res.exit_code == 0
    assert "Must be a valid email address." in res.output
    assert "email=alice@example.com" in res.output


def test_prompt_validator_returning_none_keeps_value():
    def check_even(n: int) -> None:
        if n % 2 != 0:
            raise click.BadParameter("Number must be even.")

    @click.command()
    def cli():
        n = click.prompt("Even", type=int, validator=check_even, max_attempts=3)
        click.echo(f"n={n}")

    runner = CliRunner()
    res = runner.invoke(cli, input="3\n4\n")
    assert res.exit_code == 0
    assert "Number must be even." in res.output
    assert "n=4" in res.output


def test_prompt_validator_exhausts_max_attempts():
    def positive(n: int) -> None:
        if n <= 0:
            raise ValueError("Must be positive.")

    @click.command()
    def cli():
        click.prompt("Count", type=int, validator=positive, max_attempts=2)

    runner = CliRunner()
    res = runner.invoke(cli, input="-1\n0\n5\n")
    assert res.exit_code == 1
    assert "Must be positive." in res.output


def test_prompt_validator_runs_before_confirmation_prompt():
    calls = []

    def min_len(s: str) -> None:
        calls.append(s)
        if len(s) < 6:
            raise ValueError("Too short.")

    @click.command()
    def cli():
        pw = click.prompt(
            "Password",
            validator=min_len,
            confirmation_prompt=True,
            max_attempts=3,
        )
        click.echo(f"ok:{pw}")

    runner = CliRunner()
    # First attempt fails validator immediately without consuming a confirmation line;
    # second attempt passes validator and uses the next line for confirmation.
    res = runner.invoke(cli, input="123\nsecret123\nsecret123\n")
    assert res.exit_code == 0
    assert "ok:secret123" in res.output
    assert calls == ["123", "secret123"]


def test_prompt_confirmation_mismatch_counts_toward_max_attempts():
    @click.command()
    def cli():
        click.prompt("Secret", confirmation_prompt=True, max_attempts=2)

    runner = CliRunner()
    res = runner.invoke(cli, input="aaa\nbbb\nccc\nddd\neee\neee\n")
    assert res.exit_code == 1
    assert "do not match" in res.output


def test_prompt_validator_masks_hidden_input_in_error_message():
    def bad_secret(s: str) -> None:
        raise ValueError(f"Weak secret {s!r} is forbidden.")

    @click.command()
    def cli():
        click.prompt("Secret", hide_input=True, validator=bad_secret, max_attempts=1)

    runner = CliRunner()
    res = runner.invoke(cli, input="TopSecret99\n")
    assert res.exit_code == 1
    assert "TopSecret99" not in res.output
    assert "'***'" in res.output


def test_confirm_max_attempts_succeeds_and_fails():
    @click.command()
    def cli():
        ans = click.confirm("Continue?", default=None, max_attempts=2)
        click.echo(f"ans={ans}")

    runner = CliRunner()
    res_ok = runner.invoke(cli, input="maybe\nyes\n")
    assert res_ok.exit_code == 0
    assert "ans=True" in res_ok.output

    res_fail = runner.invoke(cli, input="maybe\nwhat\nyes\n")
    assert res_fail.exit_code == 1
    assert "ans=True" not in res_fail.output


def test_invalid_max_attempts_raises_value_error():
    with pytest.raises(ValueError):
        click.prompt("X", max_attempts=0)
    with pytest.raises(ValueError):
        click.prompt("X", max_attempts=-2)
    with pytest.raises(ValueError):
        click.confirm("X?", max_attempts=0)
