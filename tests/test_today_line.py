from datetime import date

from marketing_ai.agents import email, instagram, linkedin
from marketing_ai.brand import Brand, today_line


def test_writers_are_told_todays_date_but_the_fact_sheet_is_not(monkeypatch):
    # Before, no writer knew the date, yet the newsletter asks for "a seasonal tip" and posts are
    # "for the coming week", so on Jan 1 a writer could plan Christmas posts or name last year.
    # The date goes in the task only. The fact check reads brief() as its facts, so a date there
    # would back a made-up "since 2027".
    b = Brand(slug="t", data={"name": "Joe's AC", "channels": ["email", "instagram", "linkedin"]})
    seen = []

    def fake(system, prompt, schema, **k):
        seen.append((system, prompt))
        return {"newsletter": {"subject": "s", "preview_text": "p", "body": "b", "send_timing": "now"},
                "follow_up_sequence": [], "posts": []}

    for mod in (email, instagram, linkedin):
        monkeypatch.setattr(mod.llm, "structured", fake)
        mod.run(b)
    t = date.today()
    line = f"Today is {t:%A}, {t:%B} {t.day}, {t.year}."
    assert len(seen) == 3
    for system, prompt in seen:
        assert prompt.startswith(line)
        assert str(t.year) not in system
    assert str(t.year) not in b.brief()


def test_today_line_reads_plainly():
    assert today_line(date(2027, 1, 1)).startswith("Today is Friday, January 1, 2027. ")
    assert today_line(date(2026, 12, 5)).startswith("Today is Saturday, December 5, 2026. ")
    assert "—" not in today_line() and ";" not in today_line()
