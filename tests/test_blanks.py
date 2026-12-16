from marketing_ai import blanks
from marketing_ai.brand import Brand


def test_possessive_blanks_match_the_saved_phone_and_hours():
    for q in ["the business's phone number", "your company's phone number", "Business’s phone number", "phone"]:
        assert blanks.key(q) == blanks.key("phone number") or blanks.key(q) == "phone", q
    assert blanks.key("your business’s hours") == blanks.key("hours")
    b = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "hours": "Mon-Fri 8-5"})
    draft = {"title": "Call us", "body": "Call [CONFIRM: the business's phone number], open [CONFIRM: your company’s hours]."}
    assert blanks.fill(draft, b, is_email=False) == ("Call us", "Call 817-555-0100, open Mon-Fri 8-5.")


def test_owner_answer_with_possessive_fills_the_same_blank_elsewhere():
    b = Brand("t", {"name": "Joe's AC", "owner_answers": {"the business's warranty": "2 years parts and labor"}})
    draft = {"title": "x", "body": "Warranty: [CONFIRM: warranty]"}
    assert blanks.fill(draft, b, is_email=False) == ("x", "Warranty: 2 years parts and labor")
    assert blanks.find("[CONFIRM: phone number] and [CONFIRM: the business's phone number]") == ["phone number"]


def test_phone_and_hours_blank_is_not_filled_with_the_phone_alone():
    draft = {"title": "x", "body": "Reach us at [CONFIRM: phone and hours]."}
    only_phone = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100"})
    assert blanks.fill(draft, only_phone, is_email=False) is None
    both = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "hours": "Mon-Fri 8-5"})
    assert blanks.fill(draft, both, is_email=False) == ("x", "Reach us at 817-555-0100, Mon-Fri 8-5.")
    swapped = {"title": "x", "body": "[CONFIRM: the business's hours and phone]"}
    assert blanks.fill(swapped, both, is_email=False) == ("x", "817-555-0100, Mon-Fri 8-5")
