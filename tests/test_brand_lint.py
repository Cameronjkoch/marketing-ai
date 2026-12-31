from marketing_ai.brand import Brand


def _lint(text, **data):
    return Brand(slug="t", data={"name": "Joe's AC", **data}).lint(text)


def test_banned_verbs_caught_in_every_form():
    for text in ("We are leveraging new tools.", "A streamlined booking page.", "This unlocks more calls.",
                 "Empowering local owners.", "Elevates your brand.", "Delving into reviews.",
                 "Revolutionizing HVAC."):
        assert any(w.startswith("banned words") for w in _lint(text)), text


def test_bare_banned_words_still_caught():
    assert "banned words: leverage, robust" in _lint("Leverage a robust plan.")


def test_similar_plain_words_not_flagged():
    for text in ("Our landscaping crew mows on Fridays.", "Unlockable gates.", "The elevator is out back.",
                 "Robustness tests.", "A seamlessly fitted door."):
        assert not any(w.startswith("banned words") for w in _lint(text)), text


def test_owner_avoid_words_match_whole_word_only():
    assert _lint("Call us cheap today.", voice={"avoid": ["cheap"]}) == ["banned words: cheap"]
    assert _lint("Cheaper parts.", voice={"avoid": ["cheap"]}) == []


def test_curly_apostrophes_match_banned_phrases():
    # AI writers and phones type the curly apostrophe. Before, "In today’s world" passed the style check.
    for text in ("In today’s world, owners are busy.", "In today‘s world.", "In todayʼs world."):
        assert "banned words: in today's world" in _lint(text), text
    # An owner's avoid word typed with a curly apostrophe still matches a straight one in a draft.
    assert _lint("We're Fort Worth's finest.", voice={"avoid": ["Fort Worth’s finest"]}) == [
        "banned words: Fort Worth’s finest"]


def test_owner_avoid_words_with_symbols_match():
    assert _lint("We are #1 in town.", voice={"avoid": ["#1"]}) == ["banned words: #1"]
    assert _lint("100% sure.", voice={"avoid": ["100%"]}) == ["banned words: 100%"]
    assert _lint("Call #12 today.", voice={"avoid": ["#1"]}) == []


def test_blank_or_number_avoid_items_do_not_crash():
    b = Brand(slug="t", data={"name": "Joe's AC", "voice": {"avoid": [None, "  ", 24, "cheap"], "use": [None]}})
    assert b.lint("Open 24 hours, cheap.") == ["banned words: 24, cheap"]
    brief = b.brief()
    assert "Never say: 24, cheap" in brief and "Phrases they like: none given" in brief


def test_default_word_the_business_uses_is_not_banned():
    # Before, "Elevate Dental" got "banned words: elevate" on every draft naming it, and the brief told
    # writers never to use the word. A landscaper's own "Landscape design" service was flagged too.
    assert _lint("Book a cleaning at Elevate Dental.", name="Elevate Dental") == []
    assert "elevate" not in Brand(slug="t", data={"name": "Elevate Dental"}).brief().split("Never use these words:")[1]
    assert _lint("Ask about landscape lighting.", services=["Landscape design", "Landscape lighting"]) == []
    assert _lint("Ask about landscape lighting.", industry="landscape contractor") == []
    # Other default words and the owner's own avoid list still count.
    assert _lint("A robust plan at Elevate Dental.", name="Elevate Dental") == ["banned words: robust"]
    assert _lint("Elevate your smile.", name="Elevate Dental", voice={"avoid": ["elevate"]}) == [
        "banned words: elevate"]
    # A business that doesn't use the word still gets the warning.
    assert _lint("The marketing landscape is changing.") == ["banned words: landscape"]


def test_double_hyphen_counts_as_a_dash():
    # Two hyphens stand in for an em dash. Before, "fast -- and cheap" passed with no warning.
    for text in ("Fast -- and cheap.", "Fast--and cheap.", "Thanks!\n-- Joe"):
        assert "contains a dash" in _lint(text), text
    # A divider line, an HTML comment and a plain hyphenated word are not dashes in the prose.
    for text in ("Intro\n\n---\n\nMore", "<!-- note -->", "A well-known shop.", "Line\n- bullet"):
        assert "contains a dash" not in _lint(text), text


def test_indented_list_item_is_not_a_dash():
    # Before, "  - Repairs" (a nested or indented bullet) read as a spaced dash and was flagged.
    for text in ("What we do\n  - Repairs\n  - Installs", " - First item", "Open\n - Mon to Fri"):
        assert "contains a dash" not in _lint(text), text
    # A spaced dash in the prose is still caught.
    for text in ("Fast - and cheap.", "Open Mon - Fri", "Done. - Joe"):
        assert "contains a dash" in _lint(text), text
