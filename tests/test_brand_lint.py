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
