from utils.currency import format_inr


def test_format_inr_uses_indian_grouping_and_paise():
    assert format_inr(1234567.8) == "₹12,34,567.80"
    assert format_inr(9876) == "₹9,876.00"
    assert format_inr(-1234.5) == "-₹1,234.50"


def test_format_inr_handles_none_and_non_finite_values():
    assert format_inr(None) == "₹0.00"
    assert format_inr(float("nan")) == "₹0.00"