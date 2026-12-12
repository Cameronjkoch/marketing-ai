from marketing_ai.verify import unsupported_numbers


def test_trailing_zero_cents_match_whole_price():
    assert unsupported_numbers("Tune-ups are $89 this fall.", "Tune-up: $89.00") == []
    assert unsupported_numbers("Tune-ups are $89.00 this fall.", "Tune-up $89") == []
    assert unsupported_numbers("Save 10% today", "save 10.0%") == []
    assert unsupported_numbers("Jobs from $1,500", "Jobs from $1,500.00") == []


def test_different_numbers_still_flagged():
    assert unsupported_numbers("Jobs from $1,500", "Jobs from $1500.50") == ["$1,500"]
    assert unsupported_numbers("Only $8.90", "Only $89") == ["$8.90"]
    assert unsupported_numbers("Since 2010", "Founded 2001") == ["2010"]
    assert unsupported_numbers("Since 2010", "since 2010") == []
