import pytest
import click
from click.exceptions import BadParameter


def test_exact_number_parsing():
    spec = click.NUMSPEC.convert("42", None, None)
    assert isinstance(spec, click.NumericSpec)
    assert spec.lower == 42.0 and spec.upper == 42.0
    assert spec.contains(42)
    assert not spec.contains(41)


def test_range_dash_parsing():
    spec = click.NUMSPEC.convert("10-20", None, None)
    assert spec.lower == 10.0 and spec.upper == 20.0
    assert spec.lower_inclusive and spec.upper_inclusive
    assert spec.contains(15)
    assert not spec.contains(9.9)
    assert not spec.contains(20.1)


def test_range_tilde_parsing():
    spec = click.NUMSPEC.convert("5~15", None, None)
    assert spec.lower == 5.0 and spec.upper == 15.0


def test_ge_parsing():
    spec = click.NUMSPEC.convert(">=5", None, None)
    assert spec.lower == 5.0 and spec.upper is None
    assert spec.lower_inclusive
    assert spec.contains(5)
    assert spec.contains(1000)


def test_gt_parsing():
    spec = click.NUMSPEC.convert(">5", None, None)
    assert spec.lower == 5.0 and spec.upper is None
    assert not spec.lower_inclusive
    assert not spec.contains(5)
    assert spec.contains(5.0001)


def test_le_parsing():
    spec = click.NUMSPEC.convert("<=10", None, None)
    assert spec.upper == 10.0 and spec.lower is None
    assert spec.upper_inclusive
    assert spec.contains(10)
    assert not spec.contains(10.1)


def test_lt_parsing():
    spec = click.NUMSPEC.convert("<10", None, None)
    assert spec.upper == 10.0 and not spec.upper_inclusive
    assert not spec.contains(10)
    assert spec.contains(9.999)


def test_invalid_spec_raises():
    with pytest.raises(BadParameter):
        click.NUMSPEC.convert("not-a-range", None, None)


def test_passthrough_of_numeric_spec_instance():
    original = click.NumericSpec(lower=1, upper=2)
    result = click.NUMSPEC.convert(original, None, None)
    assert result is original


def test_contains_and_clamp_methods():
    spec = click.NUMSPEC.convert("5-10", None, None)
    assert spec.contains(7)
    assert not spec.contains(4)
    assert spec.clamp(4) == 5.0
    assert spec.clamp(11) == 10.0
    assert spec.clamp(7) == 7.0


def test_to_info_dict_reflects_clamp_flag():
    pt = click.NumericSpecParamType(clamp=True)
    info = pt.to_info_dict()
    assert info["type"] == "numeric_spec"
    assert info["clamp"] is True


def test_exported_symbols_are_accessible():
    assert hasattr(click, "NumericSpec")
    assert hasattr(click, "NumericSpecParamType")
    assert hasattr(click, "NUMSPEC")


def test_whitespace_is_ignored():
    spec = click.NUMSPEC.convert("  3  -  7  ", None, None)
    assert spec.lower == 3.0 and spec.upper == 7.0


def test_range_lower_greater_than_upper_fails():
    with pytest.raises(BadParameter):
        click.NUMSPEC.convert("20-10", None, None)
