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


def test_phone_extension_read_in_any_spelling():
    # A site's "x12" backs a draft's "ext. 12", and the other way round.
    assert unsupported_numbers("Call (817) 555-1234 ext. 12", "Phone: 817-555-1234 x12") == []
    assert unsupported_numbers("Call 817-555-1234 x12", "Phone: 817-555-1234 ext. 12") == []
    assert unsupported_numbers("Call 817-555-1234, Ext 12", "(817) 555-1234 extension 12") == []
    assert unsupported_numbers("Call 817-555-1234", "Phone: 817-555-1234 x12") == []


def test_wrong_phone_extension_flagged():
    assert unsupported_numbers("Call 817-555-1234 x14", "Phone: 817-555-1234 x12") == ["x14"]
    assert unsupported_numbers("Call 817-555-1234 x12", "Phone: 817-555-1234") == ["x12"]
    # Only right after a phone number, so a word starting with x or ext is left alone.
    assert unsupported_numbers("Call 817-555-1234 extra early", "Phone: 817-555-1234") == []

def test_clock_times_match_in_any_spelling():
    facts = "Hours: Mon-Sat 8am-6pm"
    assert unsupported_numbers("Open 8 a.m. to 6 p.m. Saturdays", facts) == []
    assert unsupported_numbers("Open 8:00 AM to 6:00 PM", facts) == []
    assert unsupported_numbers("Open 8am to 6pm", "Hours: 8:00 AM - 6:00 PM") == []
    # The site gave no am or pm, so either reading of 8:00 is backed by it.
    assert unsupported_numbers("Doors open at 8 AM", "Hours 8:00 - 5:30") == []
    # A 24 hour time on the site backs the same time written with pm.
    assert unsupported_numbers("Open until 6pm", "Hours 08:00-18:00") == []


def test_wrong_clock_times_flagged_whole():
    facts = "Hours: Mon-Sat 8am-6pm"
    assert unsupported_numbers("Open 9am to 7pm", facts) == ["9am", "7pm"]
    assert unsupported_numbers("Open 8pm to 6am", facts) == ["8pm", "6am"]
    assert unsupported_numbers("Open 8:30 AM", facts) == ["8:30 AM"]
    # A time on the site doesn't vouch for its hour used as another number.
    assert unsupported_numbers("Over 8 years in business", "Open 8am") == ["8"]


def test_words_after_numbers_are_not_times():
    assert unsupported_numbers("5 amazing tips", "") == []
    assert unsupported_numbers("Save 20 amps", "") == ["20"]


def test_ordinals_are_checked_as_numbers():
    # A made-up anniversary is flagged, a true one isn't.
    assert unsupported_numbers("Celebrating our 30th year in business", "Family owned since 2010") == ["30th"]
    assert unsupported_numbers("Celebrating our 15th year", "Celebrating our 15th year in Lubbock") == []
    # The site's "25th anniversary" backs a draft's "25 years", and the reverse.
    assert unsupported_numbers("In business for 25 years", "Celebrating our 25th anniversary") == []
    assert unsupported_numbers("Our 25th anniversary", "25 years in business") == []
    # Street addresses and small ordinals ("your 1st visit") behave like plain numbers.
    assert unsupported_numbers("Visit us at 410 W 42nd St", "Find us at 410 W 42nd St") == []
    assert unsupported_numbers("Visit us at 410 W 43rd St", "Find us at 410 W 42nd St") == ["43rd"]
    assert unsupported_numbers("10% off your 1st visit", "10% off new clients") == []


def test_short_amounts_read_as_full_numbers():
    facts = "We have served 300 homes. Jobs start at $5,000. Over $1,500,000 in repairs. Sponsor of the 5K fun run."
    # Made-up big numbers written short used to pass with no warning ($2M was read as $2, a harmless 2).
    assert unsupported_numbers("Over 10K happy customers", facts) == ["10K"]
    assert unsupported_numbers("$2M in repairs", facts) == ["$2M"]
    # The same amount written short or long is backed by the site.
    assert unsupported_numbers("Projects from $5k", facts) == []
    assert unsupported_numbers("$1.5M in repairs", facts) == []
    assert unsupported_numbers("Join our 5K fun run", facts) == []
    # A glued m without a $ is minutes or meters, and kg is a unit, so neither is read as a scale.
    assert unsupported_numbers("a 2kg bag", facts) == []


def test_numbers_glued_to_letters_are_checked():
    """Before, a number with letters stuck to it ("10x", "20yrs", "30min") was never read, so a
    made-up "10x more calls" or "Over 20yrs experience" passed with no warning."""
    facts = "Family owned for 12 years. We answer calls within 30 minutes. Bags of 25 kg."
    assert unsupported_numbers("Get 10x more calls", facts) == ["10"]
    assert unsupported_numbers("Over 20yrs experience", facts) == ["20"]
    assert unsupported_numbers("We reply in 45min", facts) == ["45"]
    assert unsupported_numbers("2.5x faster", facts) == ["2.5"]
    # The same number written glued or spaced is backed by the site, either way round.
    assert unsupported_numbers("Over 12yrs in business", facts) == []
    assert unsupported_numbers("We reply in 30min", facts) == []
    assert unsupported_numbers("a 25kg bag", facts) == []
    assert unsupported_numbers("12 years", "Serving you for 12yrs") == []
    # Ordinals, short amounts and small harmless numbers read as before.
    assert unsupported_numbers("Our 12th year", facts) == []
    assert unsupported_numbers("Over 10K customers", facts) == ["10K"]
    assert unsupported_numbers("Print in 3D", facts) == []


def test_spelled_out_numbers_in_facts_back_digits():
    assert unsupported_numbers("Open 7 days a week", "We're open seven days a week.") == []
    assert unsupported_numbers("Over 25 years in business", "Serving Denver for twenty-five years") == []
    assert unsupported_numbers("Family run for 30 years", "Thirty years and counting") == []
    assert unsupported_numbers("12 flavors", "Twelve flavors made fresh") == []
    assert unsupported_numbers("100 jobs done", "over a hundred jobs") == []
    # A different number is still flagged, and a draft's digits are never skipped.
    assert unsupported_numbers("Open 6 days a week", "Open seven days a week") == ["6"]
    assert unsupported_numbers("Over 20 years", "twenty-five years") == ["20"]
    # Words only back numbers on the facts side, a spelled-out draft number adds no backing.
    assert unsupported_numbers("Open 7 days, seven days a week", "Open 6 days") == ["7"]


def test_start_of_an_hours_range_is_read_as_a_time():
    # "8-5pm" puts the am or pm on the end time only. Before, the 8 was read as a plain number, so
    # a draft with the site's own hours got "numbers not in the facts: 8".
    facts = "Hours: Mon-Fri 8am-5pm"
    assert unsupported_numbers("Open 8-5pm weekdays", facts) == []
    assert unsupported_numbers("Open 8 to 5 p.m. weekdays", facts) == []
    assert unsupported_numbers("Open 8:30–5pm", "Hours 8:30 AM - 5:00 PM") == []
    # The site wrote the range the short way, so it backs the same hours written in full.
    assert unsupported_numbers("Open 8am to 5pm", "Hours: 8-5pm") == []
    # Wrong hours written as a range are still flagged.
    assert unsupported_numbers("Open 9-5pm weekdays", facts) == ["9"]
    # A count before a time is not a range start.
    assert unsupported_numbers("Over 8 years, open until 5pm", facts) == ["8"]


def test_hours_range_with_no_am_or_pm_is_read_as_times():
    # "Mon-Fri 8-5" is business hours. Before, it was read as the numbers 8 and 5, so the site's own
    # hours didn't back a draft's "8am to 5pm" and the owner got a false "numbers not in the facts".
    facts = "Hours: Mon-Fri 8-5, Sat 10 to 2, Sun 12-4"
    assert unsupported_numbers("Open 8am to 5pm weekdays, Saturday 10am-2pm, Sunday noon", facts) == []
    assert unsupported_numbers("Open Sunday 12pm to 4pm", facts) == []
    assert unsupported_numbers("Open 7:30am-4:30pm", "Hours 7:30-4:30") == []
    # A draft writing the short range is backed by the site's full hours too.
    assert unsupported_numbers("Open 8-5 weekdays", "Hours: Mon-Fri 8am-5pm") == []
    # Wrong hours, or the right numbers on the wrong side of noon, are still flagged.
    assert unsupported_numbers("Open 9am to 5pm", facts) == ["9am"]
    assert unsupported_numbers("Open 8pm to 5am", facts) == ["8pm", "5am"]
    # A rising range is a count, not hours, so it backs no times.
    assert unsupported_numbers("Groups of 2-10, open till 10pm", "Groups of 2-10") == ["10pm"]
    # A date is not a range.
    assert unsupported_numbers("Open until 5pm", "Since 12-5-2019") == ["5pm"]


def test_hours_range_with_the_same_hour_on_both_ends_is_read_as_times():
    # "Open daily 9-9" is 9am to 9pm. Before, it was read as the plain number 9, so the site's own
    # hours didn't back a draft's "9am-9pm" and the owner got a false "numbers not in the facts".
    assert unsupported_numbers("Open 9am-9pm every day", "Open daily 9-9") == []
    assert unsupported_numbers("Open 7am to 7pm", "Hours: Mon-Sat 7 to 7") == []
    assert unsupported_numbers("Open 9-9 daily", "Hours 9am to 9pm") == []
    # Wrong hours are still flagged.
    assert unsupported_numbers("Open 9am-10pm", "Open daily 9-9") == ["10pm"]
    assert unsupported_numbers("Open 8am-8pm", "Open daily 9-9") == ["8am", "8pm"]


def test_hours_range_written_with_until_till_or_through_is_read_as_times():
    # "Hours 9 until 5" is 9am to 5pm, the same as "9-5". Before, only a dash or "to" counted, so the
    # site's own hours were read as the plain numbers 9 and 5 and a right "9am to 5pm" was flagged.
    assert unsupported_numbers("Open 9am to 5pm", "Hours: 9 until 5") == []
    assert unsupported_numbers("Open 9am to 5pm", "Open Mon-Fri 9 till 5") == []
    assert unsupported_numbers("Open 9am to 5pm", "Open 9 'til 5") == []
    assert unsupported_numbers("Open 9am to 5pm", "Open 9 thru 5") == []
    assert unsupported_numbers("Open 8am", "Mon-Fri 8 through 5") == []
    assert unsupported_numbers("Open at 8am Saturday", "Sat 8 until noon") == []
    assert unsupported_numbers("Open at 8am Saturday", "Sat 8 till 2pm") == []
    assert unsupported_numbers("Open 9 until 5", "Open 9am - 5pm") == []
    assert unsupported_numbers("Open 9a til 5p", "Hours 9am-5pm") == []
    # Wrong hours are still flagged, and a count range is still a count.
    assert unsupported_numbers("Open 10am to 5pm", "Hours: 9 until 5") == ["10am"]
    assert unsupported_numbers("Groups of 10 to 12", "Groups of 10 until 12") == []
    assert unsupported_numbers("Groups of 10 to 14", "Groups of 10 until 12") == ["14"]


def test_scale_words_after_numbers_read_as_full_numbers():
    """Before, "$2 million" was read as $2 (a harmless 2), so a made-up amount passed with no
    warning, and a right "$1.5 million" was flagged as "$1.5" though the site said $1,500,000."""
    facts = "We have served 300 homes. Over $1,500,000 in repairs. 3,000 jobs done."
    assert unsupported_numbers("$2 million in repairs", facts) == ["$2 million"]
    assert unsupported_numbers("Over 5 Million customers", facts) == ["5 Million"]
    assert unsupported_numbers("Over 2 thousand homes", facts) == ["2 thousand"]
    # The same amount written with a word, short, or in full is backed by the site, either way round.
    assert unsupported_numbers("$1.5 million in repairs", facts) == []
    assert unsupported_numbers("3 thousand jobs", facts) == []
    assert unsupported_numbers("$1.5M in repairs", "Over $1.5 million in repairs") == []
    # A plural like "2019 Millions of people" isn't a scale, so the 2019 is read on its own.
    assert unsupported_numbers("Since 2019 millions of people", "Since 2019") == []


def test_noon_and_midnight_in_the_facts_back_12pm_and_12am():
    # Before, a site saying "9am to noon" didn't back a draft's "9am to 12pm", so the owner's
    # own hours got "numbers not in the facts: 12pm".
    assert unsupported_numbers("Open 9am to 12pm Saturday", "Saturday 9am to noon") == []
    assert unsupported_numbers("Open 6pm to 12am Friday", "Friday 6pm to Midnight") == []
    assert unsupported_numbers("Open 6pm to 12:00 a.m.", "Friday 6pm to midnight") == []
    # Wrong hours are still flagged, and noon doesn't back midnight or the other way round.
    assert unsupported_numbers("Open 9am to 1pm Saturday", "Saturday 9am to noon") == ["1pm"]
    assert unsupported_numbers("Open until 12am", "Open until noon") == ["12am"]
    assert unsupported_numbers("Open until 12pm", "Open until midnight") == ["12pm"]


def test_hours_range_ending_at_noon_backs_its_start():
    """A site saying "Sat 9 to noon" didn't back a draft's "9am", since the 9 was read as the plain number 9,
    so the owner's own Saturday hours got a false "numbers not in the facts: 9am" warning."""
    assert unsupported_numbers("Saturday 9am-12pm", "Sat 9 to noon") == []
    assert unsupported_numbers("Saturday 9am to noon", "Sat 9 - noon") == []
    assert unsupported_numbers("Open 6pm to midnight", "Open 6 to midnight") == []
    assert unsupported_numbers("Saturday 9am-12pm", "Saturday 9am-noon") == []
    # A draft's own "9-noon" is backed by the site's 9am, and wrong hours are still flagged.
    assert unsupported_numbers("Sat 9-noon", "Saturday 9am to 12pm") == []
    assert unsupported_numbers("Saturday 10am-12pm", "Sat 9-noon") == ["10am"]
    assert unsupported_numbers("Saturday 9am-12pm", "Sat 9:30 to noon") == ["9am"]


def test_hours_range_starting_at_noon_reads_its_end_as_pm():
    """A site saying "Sunday noon-6" didn't back a draft's "6pm", since the 6 was read as the plain number 6,
    so the owner's own Sunday hours got a false "numbers not in the facts: 6pm" warning."""
    assert unsupported_numbers("Sunday 12pm to 6pm", "Sunday noon-6") == []
    assert unsupported_numbers("Sat noon to 8pm", "Sat noon until 8") == []
    assert unsupported_numbers("Sunday 12pm-5:30pm", "Sun midday to 5:30") == []
    # A draft's own "noon to 6" is backed by the site's 6pm, and wrong hours are still flagged.
    assert unsupported_numbers("Sunday noon to 6", "Sun 12pm-6pm") == []
    assert unsupported_numbers("Sunday 12pm to 7pm", "Sunday noon-6") == ["7pm"]
    assert unsupported_numbers("Sunday noon to 7", "Sun 12pm-6pm") == ["noon to 7"]
    # An end with its own am or pm is read by the clock time rule, as before.
    assert unsupported_numbers("Sunday 12pm to 6pm", "Sunday noon-6pm") == []


def test_spelled_out_hundreds_and_thousands_back_digits():
    # "two hundred" on the site is 200, not just 2 and 100.
    assert unsupported_numbers("Over 200 five-star reviews", "Over two hundred five-star reviews") == []
    assert unsupported_numbers("1,500 homes painted", "We've painted fifteen hundred homes") == []
    assert unsupported_numbers("250 families", "two hundred and fifty families served") == []
    assert unsupported_numbers("3,000 customers", "Three thousand customers") == []
    assert unsupported_numbers("$2 million in repairs", "two million dollars in repairs") == []
    # Wrong numbers are still caught.
    assert unsupported_numbers("300 reviews", "two hundred reviews") == ["300"]
    assert unsupported_numbers("2,000 customers", "three thousand customers") == ["2,000"]


def test_spelled_out_count_before_five_star_is_not_read_as_one_number():
    # "two hundred five-star reviews" is 200 reviews rated five stars, not 205.
    assert unsupported_numbers("Over two hundred five-star reviews", "Over 200 five-star reviews") == []
    assert unsupported_numbers("Two hundred five star reviews", "200 five star reviews on Google") == []
    assert unsupported_numbers("Over 200 five-star reviews", "Over two hundred five-star reviews") == []
    # A made-up count is still caught, by its real value.
    assert unsupported_numbers("Three hundred five-star reviews", "200 five-star reviews") == ["Three hundred"]
    # A real 205 written out is still read as 205.
    assert unsupported_numbers("two hundred five jobs done", "205 jobs done") == []
    assert unsupported_numbers("two hundred five jobs done", "200 jobs done") == ["two hundred five"]


def test_short_am_pm_hours_range_is_read_as_times():
    # Small business sites often shorten hours to "M-F 8a-5p" or "Sat 9:30a - 2p". Before, "8a" and
    # "5p" were read as the plain numbers 8 and 5, so the owner's own hours in a draft ("8am-5pm")
    # got a false "numbers not in the facts" warning.
    assert unsupported_numbers("Open Mon-Fri 8am-5pm", "Hours: M-F 8a-5p") == []
    assert unsupported_numbers("Saturday 9:30am to 2pm", "Sat 9:30a - 2p") == []
    assert unsupported_numbers("Open 7am to 6pm", "Open 7A-6P daily") == []
    assert unsupported_numbers("Open 8a-5p", "Open 8:00 AM to 5:00 PM") == []
    # Wrong hours are still caught, written either way
    assert unsupported_numbers("Open 7am-5pm", "Hours: M-F 8a-5p") == ["7am"]
    assert unsupported_numbers("Open 8a-6p", "Open 8am to 5pm") == ["8a-6p"]
    # A letter after a number outside an hours range is not a time ("Suite 8A" stays the number 8)
    assert unsupported_numbers("Visit us at 8am", "Suite 8A") == ["8am"]


def test_short_am_pm_hours_range_with_dots_is_read_as_times():
    # Some sites write the short hours with a dot after the a or p ("M-F 8a.-5p."). Before, the dot
    # stopped the hours match, so 8 and 5 were read as plain numbers and a draft quoting the owner's
    # own hours ("8am-5pm") got a false "numbers not in the facts" warning.
    assert unsupported_numbers("Open Mon-Fri 8am-5pm", "Hours: M-F 8a.-5p.") == []
    assert unsupported_numbers("Saturday 9:30am to 2pm", "Sat 9:30a. - 2p.") == []
    assert unsupported_numbers("Open 8a.-5p.", "Open 8:00 AM to 5:00 PM") == []
    # Wrong hours are still caught
    assert unsupported_numbers("Open 7am-5pm", "Hours: M-F 8a.-5p.") == ["7am"]
    # A dotted letter outside an hours range is still a number ("Suite 8A." stays 8)
    assert unsupported_numbers("Visit us at 8am", "Suite 8A.") == ["8am"]


def test_numbers_a_draft_spells_out_are_checked():
    """Before, only digits in a draft were read, so a made-up "Over thirty years" or "fifteen percent
    off" passed the number check while "30 years" or "15%" was flagged."""
    facts = "Family owned for over 20 years. 10% off for seniors. Open seven days a week. Over two hundred reviews."
    assert unsupported_numbers("Over thirty years of experience", facts) == ["thirty"]
    assert unsupported_numbers("Get Fifteen percent off today", facts) == ["Fifteen"]
    assert unsupported_numbers("Twenty-five years in business", facts) == ["Twenty-five"]
    assert unsupported_numbers("Three hundred happy reviews", facts) == ["Three hundred"]
    # Spelled-out numbers the site backs, in words or digits, still pass, and small ones stay harmless.
    assert unsupported_numbers("Over twenty years, ten percent off for seniors", facts) == []
    assert unsupported_numbers("Open 7 days, seven days a week", facts) == []
    assert unsupported_numbers("Two hundred reviews and counting", facts) == []
    assert unsupported_numbers("One or two visits is all it takes", facts) == []
    # The same number in digits and words is listed once, and a scale word after digits stays with them.
    assert unsupported_numbers("Open 7 days, seven days a week", "Open 6 days") == ["7"]
    assert unsupported_numbers("Over 2 thousand homes", "300 homes") == ["2 thousand"]


def test_spelled_out_ordinals_are_checked():
    """A draft's "6th generation" was checked, but "sixth generation" or "our thirtieth year" wasn't read
    at all, so a made-up family history passed with no warning. Ordinal words now count both ways
    (small ones like "fourth" stay harmless, the same as "4th")."""
    facts = "Family owned since 1985. Now run by the 3rd generation. Celebrating our twenty-fifth year."
    assert unsupported_numbers("A sixth generation family business", facts) == ["sixth"]
    assert unsupported_numbers("Celebrating our Thirtieth year", facts) == ["Thirtieth"]
    assert unsupported_numbers("Our twenty-sixth anniversary", facts) == ["twenty-sixth"]
    # The site backs them in digits or words, either way round, and small ones stay harmless.
    assert unsupported_numbers("Run by the third generation", facts) == []
    assert unsupported_numbers("Our 25th year in business", facts) == []
    assert unsupported_numbers("Celebrating our twenty-fifth year", facts) == []
    assert unsupported_numbers("Book your first visit, then a second one", facts) == []
    # Plurals and other words that start the same way are not ordinals.
    assert unsupported_numbers("Done in seconds, fourths of a cup", facts) == []


def test_twelve_noon_and_twelve_midnight_are_read_as_times():
    """"12 noon" was read as the plain number 12, so a draft's "Open until 12 noon" was flagged even when the
    site said 12pm, and a site's "9 to 12 noon" didn't back a draft's "9am". Wrong hours are still flagged."""
    assert unsupported_numbers("Open until 12 noon Sat", "Sat 9am-12pm") == []
    assert unsupported_numbers("Sat 9am-12pm", "Saturday 9 to 12 noon") == []
    assert unsupported_numbers("Sun 12pm to 6pm", "Sunday 12:00 noon-6") == []
    assert unsupported_numbers("Closes at 12 midnight", "Open 9am-12am") == []
    # Wrong hours, and a plain 12 that isn't a time, are still flagged.
    assert unsupported_numbers("Open until 12 noon", "Open 9am-5pm") == ["12 noon"]
    assert unsupported_numbers("Open until 12 midnight", "Open until noon") == ["12 midnight"]
    assert unsupported_numbers("Sat 10am", "Saturday 9 to 12 noon") == ["10am"]
    assert unsupported_numbers("12 people on staff", "Open until 12 noon") == ["12"]


def test_dozen_is_read_as_its_number():
    facts = "We fix roofs in Fort Worth. Open Mon-Fri 8am-5pm."
    # A made-up count written with "dozen" is flagged. Before, it passed with no warning.
    assert unsupported_numbers("Over two dozen 5-star reviews", facts) == ["two dozen"]
    assert unsupported_numbers("A dozen crews ready", facts) == ["A dozen"]
    assert unsupported_numbers("We run 3 dozen trucks", facts) == ["3 dozen"]
    assert unsupported_numbers("half a dozen trucks", facts) == ["half a dozen"]
    # The site's "dozen" backs the same number in digits, and the other way.
    assert unsupported_numbers("12 years in business", "A dozen years in business") == []
    assert unsupported_numbers("A dozen years in business", "12 years in business") == []
    assert unsupported_numbers("two dozen trucks", "24 trucks") == []
    assert unsupported_numbers("6 trucks", "half-dozen trucks") == []
    assert unsupported_numbers("13 cookies", "a baker's dozen cookies") == []
    assert unsupported_numbers("a baker's dozen cookies", "12 cookies") == ["baker's dozen"]
    # "dozens" has no set number, so it is left alone.
    assert unsupported_numbers("dozens of roofs", facts) == []


def test_counted_decades_are_read_as_years():
    facts = "We fix roofs in Fort Worth. Open Mon-Fri 8am-5pm."
    # A made-up "two decades" is flagged. Before, "decades" wasn't read and it passed with no warning.
    assert unsupported_numbers("Over two decades of experience", facts) == ["two decades"]
    assert unsupported_numbers("3 decades in business", facts) == ["3 decades"]
    # The site's decades back the same years in digits or words, and the other way.
    assert unsupported_numbers("20 years in business", "Over two decades in business") == []
    assert unsupported_numbers("twenty years of roofs", "two decades of roofs") == []
    assert unsupported_numbers("nearly two decades", "20 years in business") == []
    # No set number, or a stretch of time rather than a claim, is left alone.
    for text in ("for decades", "many decades", "a decade of service", "over the past decade"):
        assert unsupported_numbers(text, facts) == []


def test_centuries_are_read_as_years():
    facts = "We fix roofs in Fort Worth. Open Mon-Fri 8am-5pm."
    # A made-up century claim is flagged. Before, "century" wasn't read and it passed with no warning.
    assert unsupported_numbers("Over half a century of service", facts) == ["half a century"]
    assert unsupported_numbers("A quarter century of fixing roofs", facts) == ["A quarter century"]
    assert unsupported_numbers("a quarter of a century", facts) == ["a quarter of a century"]
    assert unsupported_numbers("Serving Fort Worth for over a century", facts) == ["a century"]
    assert unsupported_numbers("Two centuries of craft", facts) == ["Two centuries"]
    # The site's centuries back the same years in digits or words, and the other way.
    assert unsupported_numbers("50 years in business", "Half a century in business") == []
    assert unsupported_numbers("fifty years of roofs", "half a century of roofs") == []
    assert unsupported_numbers("25 years", "a quarter-century in business") == []
    assert unsupported_numbers("over a century", "100 years of service") == []
    # No set number, or a stretch of time rather than a claim, is left alone.
    for text in ("for centuries", "many centuries", "over the past century", "a century ago"):
        assert unsupported_numbers(text, facts) == []


def test_site_short_millions_back_a_drafts_spelled_out_amount():
    """Before, the site's "1M+ customers" was read as a bare 1, so a right "1 million customers"
    was flagged. A capital M or B after a number on the facts side now counts as millions or billions."""
    assert unsupported_numbers("Over 1 million customers", "1M customers served") == []
    assert unsupported_numbers("Over 1 million customers", "1M+ customers served") == []
    assert unsupported_numbers("2 million downloads", "2M+ downloads") == []
    assert unsupported_numbers("3 billion views", "3B views") == []
    # Lowercase m stays minutes or meters, MB is a file size, and a different amount is still flagged.
    assert unsupported_numbers("10 million swimmers", "a 10m pool") == ["10 million"]
    assert unsupported_numbers("1 million files", "1MB limit") == ["1 million"]
    assert unsupported_numbers("7 million customers", "1M customers") == ["7 million"]


def test_draft_short_millions_are_checked():
    """Before, a made-up "Over 2M customers served" was read as a bare 2, a harmless number, so it
    passed with no warning. A capital M or B after a number in a draft now counts as millions or billions."""
    assert unsupported_numbers("Over 2M customers served", "Family owned since 2010") == ["2M"]
    assert unsupported_numbers("Over 5B views", "Family owned since 2010") == ["5B"]
    assert unsupported_numbers("2M+ downloads", "2M+ downloads") == []
    assert unsupported_numbers("2M downloads", "2 million downloads") == []
    assert unsupported_numbers("$2M in repairs", "Since 2010") == ["$2M"]
    # Lowercase m is minutes or meters, and MB is a file size, so those stay as they were.
    assert unsupported_numbers("a 25m pool", "a 25m pool") == []
    assert unsupported_numbers("a 5 min drive and a 2m wall", "a 5 min drive") == []
    assert unsupported_numbers("2MB upload limit", "Since 2010") == []


def test_short_year_with_apostrophe_is_read_as_the_full_year():
    # A draft's "since '98" is backed by the site's 1998, and the other way round.
    assert unsupported_numbers("Family owned since '98.", "Family owned since 1998") == []
    assert unsupported_numbers("Family owned since 1998.", "Est. '98 in Fort Worth") == []
    assert unsupported_numbers("Founded in ’05.", "Founded in 2005") == []
    assert unsupported_numbers("Hits from the '90s every night.", "Playing the 1990s best") == []
    # A wrong short year is still flagged, as the year it means.
    assert unsupported_numbers("Family owned since '98.", "Family owned since 2005") == ["'98"]
    # A quoted count is not a year.
    assert unsupported_numbers("'25 years' of service", "25 years of service") == []
    assert unsupported_numbers("'27 years' of service", "25 years of service") == ["27"]


def test_a_million_and_half_a_million_are_read():
    from marketing_ai.verify import unsupported_numbers
    facts = "Joe's Plumbing serves Fort Worth. Call 817-555-0123."
    # A made-up "a million" or "half a million" is flagged, the same as "a thousand".
    assert unsupported_numbers("Over a million gallons pumped", facts) == ["million"]
    assert unsupported_numbers("Half a million customers served", facts) == ["Half a million"]
    assert unsupported_numbers("Over a billion views", facts) == ["billion"]
    # The site backs it in words or digits, and the other way round.
    assert unsupported_numbers("Over a million gallons", "Over 1,000,000 gallons pumped") == []
    assert unsupported_numbers("Half a million served", "500,000 customers served") == []
    assert unsupported_numbers("500,000 customers", "half a million customers") == []
    assert unsupported_numbers("Two billion views", "2,000,000,000 views") == []
    # Figures of speech are not claims.
    assert unsupported_numbers("Thanks a million for reading", facts) == []
    assert unsupported_numbers("One in a million service", facts) == []


def test_glued_size_reads_both_numbers():
    # "5x7" on the site backs a draft's "5 x 7", and the other way round. Before, the 7 after a glued x
    # was never read, so the right size was flagged and a made-up "9x12" was checked for the 9 only.
    assert unsupported_numbers("We print 5 x 7 and 8 x 10 prints.", "We do 5x7 prints and 8X10 frames.") == []
    assert unsupported_numbers("We do 5x7 prints and 4×6 cards.", "We print 5 x 7 prints and 4 x 6 cards.") == []
    assert unsupported_numbers("We do 9x12 prints.", "We print 5 x 7 prints.") == ["9", "12"]
    assert unsupported_numbers("We do 5x12 prints.", "We print 5 x 7 prints.") == ["12"]
    # A lone multiplier and a phone extension are read as before.
    assert unsupported_numbers("Get 10x more calls.", "hello") == ["10"]
    assert unsupported_numbers("Call 817-555-1234 x12.", "Phone 817-555-1234 ext. 12") == []


def test_whole_number_with_a_half_or_quarter_is_read_as_one_number():
    # "4½" and "3 1/2" are read as 4.5 and 3.5 on both sides. Before, "4½" wasn't read at all, so a made-up
    # "Rated 4½ stars" passed, and the site's "3 1/2 hours" didn't back a draft's "3.5 hours".
    assert unsupported_numbers("Rated 4½ stars", "We fix roofs.") == ["4½"]
    assert unsupported_numbers("Rated 4.5 stars", "Rated 4½ stars on our site") == []
    assert unsupported_numbers("Rated 4½ stars", "Rated 4.5 stars") == []
    assert unsupported_numbers("Classes run 3.5 hours", "Each class is 3 1/2 hours long") == []
    assert unsupported_numbers("Classes run 3 ½ hours", "Each class is 3.5 hours long") == []
    assert unsupported_numbers("Pipes up to 2¾ inches and trails of 1 1/4 miles", "2.75 inch pipe, 1.25 mile trail") == []
    assert unsupported_numbers("Classes run 6 1/2 hours", "Each class is 3 1/2 hours long") == ["6 1/2"]
    # Open 24/7, dates and other fractions read as before.
    assert unsupported_numbers("Open 24/7", "We are open 24/7") == []
    assert unsupported_numbers("Sale ends 12/25", "hello") == ["12", "25"]
    assert unsupported_numbers("Over 30 years", "30 years in business") == []


def test_site_half_off_backs_draft_fifty_percent():
    # Before, a site's "Half off appetizers" didn't back a draft's right "50% off", a false warning.
    for site in ("Half off appetizers on Tuesdays.", "Half-price wings every Monday.", "All shirts half priced.",
                 "HALF PRICE oil changes."):
        assert unsupported_numbers("Get 50% off this week.", site) == [], site
        assert unsupported_numbers("Save 50 percent this week.", site) == [], site
    # Other numbers are still checked, and a site's plain "half" ("half an hour") backs nothing.
    assert unsupported_numbers("Get 60% off this week.", "Half off appetizers.") == ["60%"]
    assert unsupported_numbers("Get 50% off this week.", "Ready in half an hour.") == ["50%"]
    assert unsupported_numbers("Get 50% off this week.", "Our other half runs the office.") == ["50%"]


def test_small_prices_and_percents_are_checked():
    # Before, "$5" and "5%" counted as harmless small numbers, so a made-up "Save $5" passed when the
    # site said "$50 off", and a made-up "3% off" passed with no warning.
    assert unsupported_numbers("Save $5 on your first visit", "$50 off your first visit") == ["$5"]
    assert unsupported_numbers("Only $3 a slice", "Slices are $4") == ["$3"]
    assert unsupported_numbers("Get 5% off", "10% off for seniors") == ["5%"]
    assert unsupported_numbers("Save $5 today", "Save $5.00 today") == []
    assert unsupported_numbers("Get 3% back", "3% cash back") == []
    # Plain small numbers stay harmless.
    assert unsupported_numbers("Book in 2 clicks and get 1 free visit", "Book online") == []


def test_spelled_out_small_prices_and_percents_are_checked():
    # Before, "five percent" and "three dollars" counted as harmless small words, so a made-up
    # "five percent off" passed while the same claim written "5% off" was flagged.
    assert unsupported_numbers("Get five percent off", "10% off for seniors") == ["five percent"]
    assert unsupported_numbers("Only three dollars a slice", "Slices are $4") == ["three dollars"]
    assert unsupported_numbers("Two bucks off any coffee", "Fresh coffee daily") == ["Two bucks"]
    assert unsupported_numbers("Save five per cent", "We sell candles") == ["five per cent"]
    # Backed by the site, in digits or in words, it passes.
    assert unsupported_numbers("Get five percent off", "5% off your first order") == []
    assert unsupported_numbers("Only three dollars a slice", "Slices are $3") == []
    assert unsupported_numbers("Save 5% today", "Save five percent today") == []
    # Plain small words stay harmless.
    assert unsupported_numbers("Book in two clicks and get one free visit", "Book online") == []
