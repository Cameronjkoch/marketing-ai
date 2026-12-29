"""GEO score: how ready a business is to be recommended by AI assistants.

Every point in the score comes from something we measured, and the breakdown
says what. We only report AI platforms we actually queried. Platforms we can't
query are shown as "not measured" instead of a made up number.
"""
import re
import unicodedata
from urllib.parse import urlparse

from . import llm
from .brand import Brand

ASSISTANT_SYSTEM = (
    "You are a helpful AI assistant. A local customer is asking you for help. Search the web, "
    "then answer the way a good assistant would, naming the specific businesses you'd recommend "
    "and why. Be concise."
)

MENTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "businesses_named": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["index", "businesses_named"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["answers"],
    "additionalProperties": False,
}

# ---------- AI platforms we can ask ----------
# Each platform is a function: question -> (answer text, cited URLs). Add a new AI by writing
# one function and registering it below. Anything not registered is shown as "not measured".


def _ask_azure_gpt(question: str) -> tuple[str, list[str]]:
    from . import azure_gpt
    answer, urls, usage = azure_gpt.ask(question, ASSISTANT_SYSTEM)  # always searches the web first
    llm.add_usage(usage.get("input", 0), usage.get("output", 0), searches=1)
    return answer, urls


CORE_PLATFORM = "ChatGPT models (Azure + web)"  # the measurement the score depends on
PLATFORMS = {CORE_PLATFORM: _ask_azure_gpt}
LAST_ERRORS: dict[str, str] = {}  # platform -> why it failed during the latest measurement
ALL_PLATFORM_NAMES = [CORE_PLATFORM, "Claude", "Perplexity", "Gemini", "Copilot"]


def active_platforms() -> dict:
    """Platforms that are set up right now."""
    return dict(PLATFORMS)


def platform_status() -> dict:
    active = {k: v for k, v in active_platforms().items() if k not in LAST_ERRORS}
    failed = {k: "failed" for k in LAST_ERRORS}
    return {**{name: ("measured" if name in active else "not measured")
            for name in list(active) + [n for n in ALL_PLATFORM_NAMES if n not in active and not
                                        any(n.split()[0] == a.split()[0] for a in list(active) + list(failed))]},
            **failed}


_ORDINALS = {"1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth",
             "6th": "sixth", "7th": "seventh", "8th": "eighth", "9th": "ninth", "10th": "tenth"}


def _norm(s: str) -> str:
    # Accents dropped, so "Café Brazil" and "Cafe Brazil" (the way AI answers often write it) match.
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    # Apostrophes join a word instead of splitting it, so "Joes Pizza" (typed on a phone) and
    # "Joe's Pizza" or "Joe’s Pizza" (as AI writes it) match. Before, "Joe's" read as "joe s".
    s = re.sub(r"['`‘’ʼ]", "", s).lower()
    # A single letter joined to a number by a dash is one word, so "A1 Plumbing" and "A-1 Plumbing" (or
    # "K9" and "K-9") match. Before, the dash split it into "a 1", so an owner who typed "A1 Plumbing" was
    # told AI didn't name them when the answer said "A-1 Plumbing", and the other way round.
    s = re.sub(r"\b([a-z])[-‐–—](\d+)\b", r"\1\2", s)
    s = re.sub(r"\W+", " ", s).strip()
    # "1st" to "10th" are read as the word, so "1st Choice Roofing" and "First Choice Roofing" match. Before,
    # an owner who typed one form was told AI didn't name them when the answer used the other. Whole words
    # only, so "21st" and "11th" stay as written.
    s = re.sub(r"\b(?:1st|2nd|3rd|[4-9]th|10th)\b", lambda m: _ORDINALS[m.group(0)], s)
    # "Hi-Tech", "Hi Tech" and "HiTech" are one word, so "HiTech Auto Repair" and "Hi-Tech Auto Repair"
    # match. Before, the dash split it into "hi tech", so an owner who typed one form was told AI didn't
    # name them when the answer used the other. Whole words only, so "High Tech" stays as written.
    s = re.sub(r"\bhi tech\b", "hitech", s)
    # "St." and "Mt." are read as "Saint" and "Mount", so "St. Mary Animal Clinic" and "Saint Mary Animal
    # Clinic" (or "Mt. Vernon Dental" and "Mount Vernon Dental") match. Before, an owner who typed one form
    # was told AI didn't name them when the answer used the other. Whole words only, on both sides.
    return re.sub(r"\b(st|mt)\b", lambda m: {"st": "saint", "mt": "mount"}[m.group(1)], s)


# A hyphen between two letters ("Tri-County", "Re-Bath"). AI answers often write the word joined ("TriCounty").
_WORD_HYPHEN = re.compile(r"(?<=[^\W\d_])[-\u2010](?=[^\W\d_])")


def _mentioned(brand: Brand, text: str, urls: list[str]) -> bool:
    raw = text + ' ' + ' '.join(urls)
    # Each side is read as written and with word hyphens joined, so "Tri-County Roofing" and "TriCounty
    # Roofing" match both ways. Before, the hyphen split it into "tri county", so an owner who typed one
    # form was told AI didn't name them when the answer used the other. "Tri County" with a space is
    # left as written, the same as "High Tech".
    hays = {f" {_norm(raw)} ", f" {_norm(_WORD_HYPHEN.sub('', raw))} "}
    # Whole words only, so "N.A.I.L." (normalized "n a i l") can't match inside "can a i lead".
    keys = {k for n in brand.names() for k in (_norm(n), _norm(_WORD_HYPHEN.sub("", n))) if k}
    return any(f" {k} " in hay for k in keys for hay in hays)


def ask_assistants(brand: Brand) -> list[dict]:
    """Ask each tracked question fresh, with no knowledge of the client, and record the answer."""
    results = []
    LAST_ERRORS.clear()
    for platform, ask in active_platforms().items():
        got = []
        try:
            for q in brand.get("geo_queries", []):
                answer, urls = ask(q)
                got.append({"platform": platform, "query": q, "answer": answer, "sources": urls,
                            "mentioned": _mentioned(brand, answer, urls)})
        except Exception as e:
            if platform == CORE_PLATFORM:
                raise  # the core measurement; without it there is no score
            LAST_ERRORS[platform] = str(e)[:300]  # drop this AI's partial answers, never score a half run
            continue
        results += got
    if not results:
        return results

    listing = "\n\n".join(f"### Answer {i}\n{r['answer']}" for i, r in enumerate(results))
    named = llm.structured(
        "You extract names from text. Only list businesses that are written in the answer.",
        "List every business named in each answer.\n\n" + listing,
        MENTIONS_SCHEMA,
        effort="low",
    )
    for item in named["answers"]:
        if 0 <= item["index"] < len(results):
            r = results[item["index"]]
            # Only names really in the answer, and not the client. Each business once, as first written
            # ("Snooze" and "snooze." are one), and never a blank: an empty name is "in" every answer,
            # so before, the report could read "Instead it named , Snooze, Snooze".
            # Whole words only, so a name the extraction made up ("Ace") can't pass because its letters
            # sit inside another word of the answer ("place"), the same rule _mentioned uses.
            seen, kept, hay = set(), [], f" {_norm(r['answer'])} "
            for b in item["businesses_named"]:
                b, key = b.strip(), _norm(b)
                if key and key not in seen and f" {key} " in hay and not _mentioned(brand, b, []):
                    seen.add(key)
                    kept.append(b)
            r["businesses"] = kept
    for r in results:
        r.setdefault("businesses", [])
    return results


# schema.org LocalBusiness and Organization types that tell AI who the business is. A roofer
# tagged RoofingContractor or a toy shop tagged ToyStore has business schema just as much as one
# tagged LocalBusiness. This is every current (not superseded) type that is LocalBusiness,
# Organization or a subtype of either, read from schema.org's own vocabulary file
# (https://schema.org/version/latest/schemaorg-current-https.jsonld) on 2026-12-12.
BUSINESS_SCHEMA_TYPES = {t.lower() for t in """
    AccountingService AdultEntertainment Airline AmusementPark AnimalShelter ArchiveOrganization
    ArtGallery Attorney AutoBodyShop AutoDealer AutoPartsStore AutoRental AutoRepair AutoWash
    AutomatedTeller AutomotiveBusiness Bakery BankOrCreditUnion BarOrPub BeautySalon BedAndBreakfast
    BikeStore BookStore BowlingAlley Brewery CafeOrCoffeeShop Campground Casino ChildCare
    ClothingStore CollegeOrUniversity ComedyClub ComputerStore Consortium ConvenienceStore Cooperative
    Corporation CovidTestingFacility DanceGroup DaySpa Dentist DepartmentStore DiagnosticLab
    Distillery DryCleaningOrLaundry EducationalOrganization Electrician ElectronicsStore
    ElementarySchool EmergencyService EmploymentAgency EntertainmentBusiness ExerciseGym
    FastFoodRestaurant FinancialService FireStation Florist FoodEstablishment FundingAgency
    FundingScheme FurnitureStore GardenStore GasStation GeneralContractor GolfCourse GovernmentOffice
    GovernmentOrganization GroceryStore HVACBusiness HairSalon HardwareStore HealthAndBeautyBusiness
    HealthClub HighSchool HobbyShop HomeAndConstructionBusiness HomeGoodsStore Hospital Hostel Hotel
    HousePainter IceCreamShop IndividualPhysician InsuranceAgency InternetCafe JewelryStore
    LegalService Library LibrarySystem LiquorStore LocalBusiness Locksmith LodgingBusiness
    MedicalBusiness MedicalClinic MedicalOrganization MensClothingStore MiddleSchool MobilePhoneStore
    Motel MotorcycleDealer MotorcycleRepair MovieRentalStore MovieTheater MovingCompany MusicGroup
    MusicStore NGO NailSalon NewsMediaOrganization NightClub Notary OfficeEquipmentStore
    OnlineBusiness OnlineMarketplace OnlineStore Optician Organization OutletStore PawnShop
    PerformingGroup PetStore Pharmacy Physician PhysiciansOffice Plumber PoliceStation PoliticalParty
    PostOffice Preschool ProfessionalService Project PublicSwimmingPool RadioStation RealEstateAgent
    RecyclingCenter ResearchOrganization ResearchProject Resort Restaurant RoofingContractor School
    SearchRescueOrganization SelfStorage ShoeStore ShoppingCenter SkiResort SportingGoodsStore
    SportsActivityLocation SportsClub SportsOrganization SportsTeam StadiumOrArena Store TattooParlor
    TelevisionStation TennisComplex TheaterGroup TireShop TouristInformationCenter ToyStore
    TravelAgency VacationRental VeterinaryCare WholesaleStore Winery WorkersUnion
""".split()}


def _count(n: int, noun: str) -> str:
    """ "1 link", "12 links". Before, a homepage with one link or one word read "1 links" / "1 words"."""
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _clip(text: str, limit: int = 60) -> str:
    """Text cut to fit at a word break, with "..." when anything was cut. Before, the homepage heading
    was cut at 60 characters mid-word, so owners read "Found: ...for kids, adults and senio"."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 3]
    if " " in cut and text[limit - 3] != " ":
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "..."


def _signal(label, points, max_points, measured):
    return {"label": label, "points": round(points, 1), "max": max_points, "measured": measured}


_FAQ_WORDS = re.compile(r"\bfaqs?\b|frequently asked", re.IGNORECASE)
_QUESTION_WORD = re.compile(r"\bquestions?\b", re.IGNORECASE)
# "Got Questions", "Have a Question", "Still have questions", "Any questions", "Ask us a question":
# an invitation to get in touch, often written without the "?".
_ASKS_VISITOR = re.compile(r"\b(?:have|got|any|ask)\s+(?:(?:a|us|some|more|any|your)\s+){0,2}questions?\b",
                           re.IGNORECASE)


def _is_faq_heading(heading: str) -> bool:
    """True for a heading that titles an FAQ section ("FAQ", "Frequently Asked Questions", "Common
    Questions"). A contact banner like "Have questions? Call us today" asks the visitor a question,
    it isn't a list of answers, so it must not earn the FAQ points, with or without its "?". Only
    the whole word counts, so a "New Patient Questionnaire" form isn't an FAQ either."""
    if _FAQ_WORDS.search(heading):
        return True
    return bool(_QUESTION_WORD.search(heading)) and "?" not in heading and not _ASKS_VISITOR.search(heading)


def score(brand: Brand, audit: dict, answers: list[dict]) -> dict:
    has_site = "error" not in audit
    a = audit if has_site else {}
    # "https://schema.org/Plumber" and "Plumber" are the same type
    schema = [str(t).rstrip("/").rsplit("/", 1)[-1].lower() for t in a.get("schema_types", [])]
    local_schema = any(t in BUSINESS_SCHEMA_TYPES for t in schema)
    fp = a.get("faq_page") or {}
    fp_path = urlparse(fp.get("url", "")).path or "FAQ page"
    if "faqpage" in schema or any(_is_faq_heading(h) for h in a.get("h2", [])) \
            or a.get("homepage_questions", 0) >= 3:
        faq, faq_found = True, "on the homepage"
    elif fp.get("found") and fp.get("questions", 0) >= 3:
        faq, faq_found = True, f"{fp['questions']} questions on {fp_path}"
    elif fp.get("found") and fp.get("faq_schema"):
        # Counted for its FAQ markup. Its questions can sit in places we don't read as questions
        # (plain divs), so "0 questions on /faq" next to a check mark read as a contradiction.
        n = fp.get("questions", 0)
        faq, faq_found = True, f"FAQ markup on {fp_path}" + (f", {n} question{'s' if n != 1 else ''} read" if n else "")
    elif fp:
        faq, faq_found = False, f"{fp_path} linked but {'no questions found on it' if fp.get('found') else 'it did not load'}"
    else:
        faq, faq_found = False, "none on the homepage or a linked FAQ page"
    img_ok = a.get("images", 0) == 0 or a.get("images_missing_alt", 0) / max(a.get("images", 1), 1) <= 0.1

    hits = sum(r["mentioned"] for r in answers)
    n_platforms = len({r.get("platform") for r in answers}) or 1
    # One tracked question is allowed (site check, client profile), and read "0 of 1 tracked AI questions".
    what = ("tracked AI question" if len(answers) == 1 else "tracked AI questions") if n_platforms == 1 \
        else f"AI answers ({n_platforms} AIs)"
    visibility = [_signal(f"Recommended in {hits} of {len(answers)} {what}",
                          40 * hits / len(answers) if answers else 0, 40,
                          f"{hits}/{len(answers)} answers" if answers else "no tracked questions")]

    technical = [
        _signal("Business schema on homepage", 8 if local_schema else 0, 8, ", ".join(a.get("schema_types", [])) or "none found"),
        _signal("AI crawlers allowed", 8 if has_site and not a.get("ai_crawlers_blocked") else 0, 8,
                ("blocked: " + ", ".join(a["ai_crawlers_blocked"])) if a.get("ai_crawlers_blocked") else ("allowed" if has_site else "no site")),
        _signal("Sitemap", 5 if a.get("sitemap_found") else 0, 5, "found" if a.get("sitemap_found") else "missing"),
        _signal("llms.txt", 4 if a.get("llms_txt_found") else 0, 4, "found" if a.get("llms_txt_found") else "missing"),
        _signal("HTTPS", 3 if a.get("https") else 0, 3, "yes" if a.get("https") else "no"),
        _signal("robots.txt", 2 if a.get("robots_txt_found") else 0, 2, "found" if a.get("robots_txt_found") else "missing"),
    ]

    title_ok = 10 <= a.get("title_length", 0) <= 60
    meta_ok = 50 <= a.get("meta_description_length", 0) <= 160
    content = [
        _signal("Title and meta description", 3 * title_ok + 3 * meta_ok, 6,
                f"title {a.get('title_length', 0)} chars, meta {a.get('meta_description_length', 0)} chars"),
        _signal("Clear H1 heading", 4 if a.get("h1") else 0, 4, _clip((a.get("h1") or ["none"])[0])),
        _signal("Enough text for AI to quote (500+ words)", min(6, 6 * a.get("word_count", 0) / 500), 6,
                _count(a.get("word_count", 0), "word")),
        _signal("FAQ content", 7 if faq else 0, 7, faq_found),
        _signal("Image alt text", 4 if has_site and img_ok else 0, 4,
                f"{a.get('images_missing_alt', 0)} of {a.get('images', 0)} missing"),
        _signal("Internal links (10+)", min(3, 3 * a.get("internal_links", 0) / 10), 3, _count(a.get("internal_links", 0), "link")),
    ]

    if not has_site:
        for s in technical + content:
            s["measured"] = "no website"

    groups = {"AI visibility": visibility, "Technical setup": technical, "Content readiness": content}
    total = sum(s["points"] for g in groups.values() for s in g)
    return {
        "score": round(total),
        "groups": {name: {"points": round(sum(s["points"] for s in g), 1), "max": sum(s["max"] for s in g),
                          "signals": g} for name, g in groups.items()},
        "platforms": platform_status() if answers else {p: "not measured" for p in platform_status()},
        # Keep the full answer so anyone can check why a question counted as a hit or a miss.
        "answers": [{k: r.get(k) for k in ("platform", "query", "mentioned", "businesses", "sources", "answer")}
                    for r in answers],
        "site": a.get("url", brand.get("website", "")),
    }


# ---------- One measurement: audit + ask every AI + score, saved to history ----------

def measure(brand: Brand, source: str = "manual", audit: dict | None = None) -> dict:
    """Used by the Visibility agent and by weekly tracking. Records what it cost and why it ran."""
    from . import site_audit, store
    from datetime import datetime
    cost_before = llm.usage_summary()["cost_usd"]
    facts = audit if audit is not None else site_audit.audit(brand.get("website", ""))
    answers = ask_assistants(brand)
    result = score(brand, facts, answers)
    result["source"] = source
    result["measured_at"] = datetime.now().isoformat(timespec="seconds")
    result["cost_usd"] = round(llm.usage_summary()["cost_usd"] - cost_before, 4)  # estimate, Azure bills it
    result["platform_errors"] = dict(LAST_ERRORS)
    store.add_geo_snapshot(brand.slug, result)
    return result


def changes(history: list[dict]) -> dict | None:
    """What moved between the last two measurements: score, plus questions won or lost per AI."""
    if len(history) < 2:
        return None
    prev, cur = history[-2]["detail"], history[-1]["detail"]
    key = lambda a: (a.get("platform") or "Claude (web search)", a["query"])  # noqa: E731
    before = {key(a): a["mentioned"] for a in prev.get("answers", [])}
    gained, lost = [], []
    for a in cur.get("answers", []):
        k = key(a)
        if k in before and before[k] != a["mentioned"]:
            (gained if a["mentioned"] else lost).append({"platform": k[0], "query": k[1]})
    return {"from": prev["score"], "to": cur["score"], "delta": cur["score"] - prev["score"],
            "gained": gained, "lost": lost, "since": history[-2]["created_at"]}
