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


def test_phone_matches_in_any_format():
    assert unsupported_numbers("Call (817) 555-1234 today", "Phone: 817.555.1234") == []
    assert unsupported_numbers("Call 817.555.1234 today", "Phone: (817) 555-1234") == []
    assert unsupported_numbers("Call 817 555 1234", "Phone: 817-555-1234") == []


def test_wrong_phone_still_flagged_whole():
    assert unsupported_numbers("Call (817) 555-9999", "Phone: 817.555.1234") == ["(817) 555-9999"]
    # A phone number in the facts doesn't vouch for its pieces used as other numbers.
    assert unsupported_numbers("Over 817 jobs done", "Phone: 817-555-1234") == ["817"]


def test_phone_with_country_code_matches():
    assert unsupported_numbers("Call 1-817-555-1234", "Phone: (817) 555-1234") == []
    assert unsupported_numbers("Call +1 (817) 555-1234", "Phone: 817.555.1234") == []
    assert unsupported_numbers("Call 817-555-1234", "Phone: +1 817 555 1234") == []
