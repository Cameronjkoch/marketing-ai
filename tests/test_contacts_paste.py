"""Pasting an email list: rows from a spreadsheet or an email app, not only 'email, name'."""
from marketing_ai import brand, mailer
from tests.test_growth import env  # noqa: F401  (same temp data dirs)


def saved(text):
    b = brand.load("ravenmark")
    n, bad = mailer.save_contacts(b, text, "")
    return n, bad, {c["email"]: c["first_name"] for c in mailer.contacts(b)}


def test_email_first_rows_unchanged():
    n, bad, got = saved('pat@x.com, Pat\nlee@x.com\nkim@x.com, "Kim"')
    assert (n, bad, got) == (3, [], {"pat@x.com": "Pat", "lee@x.com": "", "kim@x.com": "Kim"})


def test_name_column_first_from_a_spreadsheet():
    n, bad, got = saved("Jane Smith\tJane@Example.com\nSam\tsam@example.com\t555-0100")
    assert bad == [] and got == {"jane@example.com": "Jane", "sam@example.com": "Sam"}


def test_quotes_and_email_app_format():
    n, bad, got = saved('"ann@example.com","Ann"\nBo Lee <bo@example.com>\n"Cy Diaz" <cy@example.com>')
    assert bad == [] and got == {"ann@example.com": "", "bo@example.com": "Bo", "cy@example.com": "Cy"}


def test_unclear_names_and_headers():
    n, bad, got = saved("Email, First name\nSmith, Jane, jane@example.com\nno email here\na@x.com\tb@x.com")
    # first and last name cells can't be told apart, and a second address is never a name
    assert got == {"jane@example.com": "", "a@x.com": ""}
    assert bad == ["Email, First name", "no email here"]


def test_unsubscribed_paste_keeps_every_address_written_any_way():
    """A line in the Unsubscribed box that wasn't a bare address was dropped without a word, so that
    person stayed on the list and kept getting email. Any address on a line now counts."""
    b = brand.load("ravenmark")
    unsub = ("a@x.com\nB@X.com,\nCee Dee <c@x.com>\n\"d@x.com\"\nd2@x.com, Dee\ne@x.com; f@x.com\n"
             "mailto:g@x.com\nh@x.com.\nno email here\n")
    mailer.save_contacts(b, "a@x.com\nb@x.com\nc@x.com\nz@x.com", unsub)
    assert mailer.unsubscribed(b) == {"a@x.com", "b@x.com", "c@x.com", "d@x.com", "d2@x.com", "e@x.com",
                                      "f@x.com", "g@x.com", "h@x.com"}
    assert [c["email"] for c in mailer.contacts(b)] == ["z@x.com"]


def test_email_first_rows_with_more_columns_keep_only_the_name_cell():
    """A spreadsheet row with columns after the first name used to save the rest of the row as the
    name, so the email opened "Hi Jane,Smith,555-0100,"."""
    n, bad, got = saved("jane@x.com,Jane,Smith,555-0100\npat@x.com\tPat\tLee\nkim@x.com, Kim Park\n"
                        "bo@x.com,,Bo\ncy@x.com; Cy; Diaz")
    assert bad == [] and got == {"jane@x.com": "Jane", "pat@x.com": "Pat", "kim@x.com": "Kim Park",
                                 "bo@x.com": "", "cy@x.com": "Cy"}


def test_address_copied_from_a_mailto_link_is_cleaned():
    """An address copied from a website's email link kept "mailto:" in front, so the send failed and
    an opt out of the plain address didn't match it."""
    n, bad, got = saved("mailto:Pat@x.com, Pat\nLee\tMAILTO:lee@x.com?subject=Hi\nmailto:")
    assert got == {"pat@x.com": "Pat", "lee@x.com": "Lee"}
    assert bad == ["mailto:"]
    assert mailer.clean_address(" mailto:Jane@X.com?subject=Hi ") == "jane@x.com"


def test_outreach_draft_saved_with_mailto_still_sends_to_the_cleaned_address():
    """Outreach drafts saved before 12-17 can hold meta.to as "mailto:Owner@X.com". recipients() only
    trimmed and lowercased it, so the address failed the check and the approved email was blocked as
    "no valid recipient". An opt out of the cleaned address must still stop it."""
    b = brand.load("ravenmark")
    mailer.save_contacts(b, "", "")
    d = {"kind": "outreach_email", "title": "Hi", "body": "Hello",
         "meta": {"to": " mailto:Owner@Shop.com?subject=Hi ", "first_name": "Ann"}}
    assert mailer.recipients(d, b) == [{"email": "owner@shop.com", "first_name": "Ann"}]
    mailer.save_contacts(b, "", "owner@shop.com")
    assert mailer.recipients(d, b) == []


def test_reply_to_and_test_address_copied_from_a_mailto_link_are_cleaned(monkeypatch):
    """The reply-to box and the send-test box refused "mailto:jane@shop.com" copied from the owner's own
    email link as not an email address, while the contact list cleaned it."""
    import pytest
    b = brand.load("ravenmark")
    data = mailer.save_sender(b, {"from_name": "Shop", "reply_to": " mailto:Jane@Shop.com?subject=Hi ",
                                  "mailing_address": "1 Main St"})
    assert data["reply_to"] == "jane@shop.com" and mailer.sender(b)["reply_to"] == "jane@shop.com"
    assert mailer.save_sender(b, {"reply_to": ""})["reply_to"] == ""
    assert mailer.save_sender(b, {"reply_to": "mailto:"})["reply_to"] == ""  # same as a blank box
    with pytest.raises(ValueError):
        mailer.save_sender(b, {"reply_to": "not an email"})
    sent = []
    monkeypatch.setattr(mailer, "_deliver", lambda msgs: sent.extend(msgs) or {"sent": len(msgs)})
    d = {"id": 0, "kind": "newsletter", "title": "Hello", "body": "Hi {first_name}", "meta": {}}
    mailer.send_test(d, b, "MAILTO:Me@Shop.com")
    assert sent[0]["To"] == "me@shop.com" and sent[0]["Subject"] == "[TEST] Hello"
    with pytest.raises(ValueError):
        mailer.send_test(d, b, "mailto:")
