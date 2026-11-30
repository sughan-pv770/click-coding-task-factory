from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_exports_and_singleton():
    assert hasattr(click, "Duration")
    assert hasattr(click, "DURATION")
    assert isinstance(click.DURATION, click.Duration)
    assert isinstance(click.DURATION, click.ParamType)
    assert click.DURATION.name == "duration"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("500ms", timedelta(milliseconds=500)),
        ("30s", timedelta(seconds=30)),
        ("5m", timedelta(minutes=5)),
        ("2h", timedelta(hours=2)),
        ("3d", timedelta(days=3)),
        ("1w", timedelta(weeks=1)),
        ("1h30m15s", timedelta(hours=1, minutes=30, seconds=15)),
        ("2d 4h 30m 250ms", timedelta(days=2, hours=4, minutes=30, milliseconds=250)),
        ("1.5h", timedelta(hours=1, minutes=30)),
        ("1H30M", timedelta(hours=1, minutes=30)),
        ("+45s", timedelta(seconds=45)),
        ("0s", timedelta(0)),
    ],
)
def test_duration_parses_valid_expressions(raw, expected):
    assert click.DURATION.convert(raw, None, None) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "30",
        "10x",
        "1h2h",
        "5m 10M",
        "1h foo",
        "abc",
        "-",
        "+",
        "ms",
    ],
)
def test_duration_rejects_invalid_strings(bad):
    with pytest.raises(click.BadParameter):
        click.DURATION.convert(bad, None, None)


def test_duration_rejects_non_string_non_timedelta():
    with pytest.raises(click.BadParameter):
        click.DURATION.convert(42, None, None)


def test_duration_default_unit_parses_bare_numbers():
    d_sec = click.Duration(default_unit="s")
    assert d_sec.convert("45", None, None) == timedelta(seconds=45)
    assert d_sec.convert("1.5", None, None) == timedelta(seconds=1.5)
    # Explicit units still work when default_unit is set
    assert d_sec.convert("2m", None, None) == timedelta(minutes=2)

    d_ms = click.Duration(default_unit="MS")
    assert d_ms.convert("250", None, None) == timedelta(milliseconds=250)


def test_duration_negative_handling():
    with pytest.raises(click.BadParameter):
        click.DURATION.convert("-5m", None, None)
    with pytest.raises(click.BadParameter):
        click.DURATION.convert(timedelta(seconds=-1), None, None)

    neg_ok = click.Duration(allow_negative=True)
    assert neg_ok.convert("-1h30m", None, None) == timedelta(hours=-1, minutes=-30)
    assert neg_ok.convert(timedelta(seconds=-10), None, None) == timedelta(seconds=-10)


def test_duration_min_max_bounds_without_clamp():
    bounded = click.Duration(min="10s", max=timedelta(minutes=5))
    assert bounded.convert("10s", None, None) == timedelta(seconds=10)
    assert bounded.convert("5m", None, None) == timedelta(minutes=5)
    assert bounded.convert("2m", None, None) == timedelta(minutes=2)

    with pytest.raises(click.BadParameter):
        bounded.convert("5s", None, None)
    with pytest.raises(click.BadParameter):
        bounded.convert("6m", None, None)


def test_duration_min_max_with_clamping():
    clamped = click.Duration(min="10s", max="1m", clamp=True)
    assert clamped.convert("2s", None, None) == timedelta(seconds=10)
    assert clamped.convert("5m", None, None) == timedelta(minutes=1)
    assert clamped.convert("30s", None, None) == timedelta(seconds=30)
    # Negative values remain rejected when allow_negative=False even with clamp=True
    with pytest.raises(click.BadParameter):
        clamped.convert("-5s", None, None)


def test_duration_constructor_validation():
    with pytest.raises(ValueError):
        click.Duration(default_unit="years")
    with pytest.raises(ValueError):
        click.Duration(min="invalid")
    with pytest.raises(ValueError):
        click.Duration(min="10m", max="5m")


def test_duration_timedelta_passthrough_respects_bounds():
    bounded = click.Duration(min="1m", max="10m")
    assert bounded.convert(timedelta(minutes=3), None, None) == timedelta(minutes=3)
    with pytest.raises(click.BadParameter):
        bounded.convert(timedelta(seconds=30), None, None)


def test_duration_in_cli_command_and_help():
    @click.command()
    @click.option(
        "--timeout",
        type=click.Duration(min="1s", max="1h"),
        default=timedelta(seconds=30),
    )
    def run(timeout):
        click.echo(int(timeout.total_seconds()))

    runner = CliRunner()
    res_default = runner.invoke(run, [])
    assert res_default.exit_code == 0
    assert res_default.output.strip() == "30"

    res_val = runner.invoke(run, ["--timeout", "2m30s"])
    assert res_val.exit_code == 0
    assert res_val.output.strip() == "150"

    res_oob = runner.invoke(run, ["--timeout", "2h"])
    assert res_oob.exit_code == 2

    res_help = runner.invoke(run, ["--help"])
    assert res_help.exit_code == 0
    assert "DURATION" in res_help.output


def test_duration_to_info_dict():
    dt = click.Duration(
        min="5s", max="1m", clamp=True, allow_negative=False, default_unit="s"
    )
    info = dt.to_info_dict()
    assert info == {
        "param_type": "Duration",
        "name": "duration",
        "min": 5.0,
        "max": 60.0,
        "clamp": True,
        "allow_negative": False,
        "default_unit": "s",
    }
