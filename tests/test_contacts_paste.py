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
