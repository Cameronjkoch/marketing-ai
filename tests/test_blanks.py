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


def test_phone_and_hours_blank_written_with_a_symbol_or_phone_number_is_filled():
    # Writers spell the same blank "phone & hours", "phone/hours" or "phone number and hours".
    # All of them ask for both, so all of them get both from the profile.
    both = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "hours": "Mon-Fri 8-5"})
    for q in ["phone & hours", "Phone/Hours", "phone + hours", "hours & phone",
              "phone number and hours", "the business's phone number & hours"]:
        draft = {"title": "x", "body": f"Reach us at [CONFIRM: {q}]."}
        assert blanks.fill(draft, both, is_email=False) == ("x", "Reach us at 817-555-0100, Mon-Fri 8-5."), q
    only_phone = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100"})
    assert blanks.fill({"title": "x", "body": "[CONFIRM: phone & hours]"}, only_phone, is_email=False) is None
    assert blanks.find("[CONFIRM: phone & hours] [CONFIRM: phone and hours]") == ["phone & hours"]


def test_sign_off_name_blank_is_never_the_readers_name():
    # "{first_name}" is the person the email goes to. A blank asking for the owner's or sender's name
    # (a sign-off) must stay for the owner, or the email to Jane is signed "Thanks, Jane".
    b = Brand("t", {"name": "Joe's AC"})
    for q in ["owner's first name", "owner first name", "your first name", "sender first name",
              "signature name", "my first name for the sign-off"]:
        draft = {"title": "x", "body": f"Hi {{first_name}},\n\nThanks,\n[CONFIRM: {q}]"}
        assert blanks.fill(draft, b, is_email=True) is None, q
    # The reader's name still becomes the merge field.
    for q in ["first name", "customer's first name", "recipient first name", "first_name merge field",
              "your customer's first name"]:
        draft = {"title": "x", "body": f"Hi [CONFIRM: {q}],"}
        assert blanks.fill(draft, b, is_email=True) == ("x", "Hi {first_name},"), q
    # Once the owner answers the sign-off blank, it fills like any other answer.
    answered = Brand("t", {"name": "Joe's AC", "owner_answers": {"owner's first name": "Joe"}})
    draft = {"title": "x", "body": "Thanks,\n[CONFIRM: owner's first name]"}
    assert blanks.fill(draft, answered, is_email=True) == ("x", "Thanks,\nJoe")


def test_other_names_for_hours_and_phone_are_the_same_blank():
    # Writers ask for the hours as "opening hours", "store hours" or "hours of operation", and for the
    # phone as "telephone number". The owner answers one of them once, and every card fills.
    b = Brand("t", {"name": "Joe's AC", "owner_answers": {"hours": "Mon-Fri 8-5"}})
    for q in ["opening hours", "Store hours", "office hours", "hours of operation", "operating hours",
              "open hours", "your business's opening hours"]:
        draft = {"title": "x", "body": f"Open [CONFIRM: {q}]."}
        assert blanks.fill(draft, b, is_email=False) == ("x", "Open Mon-Fri 8-5."), q
    with_phone = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "hours": "Mon-Fri 8-5"})
    for q in ["telephone number", "phone #", "telephone"]:
        draft = {"title": "x", "body": f"Call [CONFIRM: {q}]."}
        assert blanks.fill(draft, with_phone, is_email=False) == ("x", "Call 817-555-0100."), q
    draft = {"title": "x", "body": "[CONFIRM: telephone and opening hours]"}
    assert blanks.fill(draft, with_phone, is_email=False) == ("x", "817-555-0100, Mon-Fri 8-5")
    assert blanks.find("[CONFIRM: hours] [CONFIRM: opening hours]") == ["hours"]
    # Hours that are a different question stay open.
    for q in ["holiday hours", "hours on Thanksgiving", "happy hour times"]:
        assert blanks.fill({"title": "x", "body": f"[CONFIRM: {q}]"}, b, is_email=False) is None, q


def test_phone_and_hours_blank_fills_from_answers_typed_on_cards():
    # The owner answered "opening hours" on one card. The phone is on the profile. A "phone and hours"
    # blank on another card has both, so it fills. Before, only profile hours counted and it stayed open.
    b = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "owner_answers": {"opening hours": "Mon-Fri 8-5"}})
    draft = {"title": "x", "body": "Reach us at [CONFIRM: phone and hours]."}
    assert blanks.fill(draft, b, is_email=False) == ("x", "Reach us at 817-555-0100, Mon-Fri 8-5.")
    # Both typed on cards, nothing on the profile.
    typed = Brand("t", {"name": "Joe's AC", "owner_answers": {"telephone number": "817-555-0100", "hours": "Mon-Fri 8-5"}})
    assert blanks.fill(draft, typed, is_email=False) == ("x", "Reach us at 817-555-0100, Mon-Fri 8-5.")
    # Still never filled with one half only.
    half = Brand("t", {"name": "Joe's AC", "owner_answers": {"hours": "Mon-Fri 8-5"}})
    assert blanks.fill(draft, half, is_email=False) is None
    # The profile still wins over an older typed answer.
    both = Brand("t", {"name": "Joe's AC", "phone": "817-555-0100", "hours": "Daily 7-7",
                       "owner_answers": {"hours": "Mon-Fri 8-5"}})
    assert blanks.fill(draft, both, is_email=False) == ("x", "Reach us at 817-555-0100, Daily 7-7.")


def test_confirmed_in_brackets_is_the_owners_text_not_a_blank():
    from marketing_ai import mailer
    text = "Your table is [Confirmed]. Bring your [Confirmation number]."
    assert blanks.find(text) == []
    assert blanks.fill({"title": "x", "body": text}, Brand("t", {"name": "Joe's AC"}), is_email=True) is None
    assert not mailer.PLACEHOLDER_RE.search(text)
    assert "has [CONFIRM] placeholders to fill in" not in Brand("t", {"name": "Joe's AC"}).lint(text)
    # Real blanks still count, with or without a colon, any case
    for real in ["[CONFIRM: phone]", "[CONFIRM]", "[confirm phone]", "[CONFIRM:hours]"]:
        assert blanks.find(real), real
        assert mailer.PLACEHOLDER_RE.search(real), real
        assert "has [CONFIRM] placeholders to fill in" in Brand("t", {"name": "Joe's AC"}).lint(real), real
