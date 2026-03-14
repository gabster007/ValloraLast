import pytest

from packages.analytics.graham import graham_intrinsic_value


def test_graham_intrinsic_value_positive() -> None:
    value = graham_intrinsic_value(eps=5.0, growth_rate_percent=6.0, aaa_yield_percent=4.4)
    assert value > 0


def test_graham_rejects_invalid_yield() -> None:
    with pytest.raises(ValueError):
        graham_intrinsic_value(eps=5.0, growth_rate_percent=6.0, aaa_yield_percent=0.0)
