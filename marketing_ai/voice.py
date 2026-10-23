"""Learn how a client writes from real samples (posts, emails, texts they wrote).

Writes clients/<slug>/voice.md, which every agent reads as part of the brief.
The raw samples are kept next to it so the guide can be relearned later.
"""
from . import llm
from .brand import Brand

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Two sentences on how this person sounds."},
        "sentence_style": {"type": "string"},
        "words_and_phrases_they_use": {"type": "array", "items": {"type": "string"}},
        "things_they_never_do": {"type": "array", "items": {"type": "string"}},
        "punctuation_and_emoji": {"type": "string"},
        "example_lines": {
            "type": "array",
            "description": "3 to 5 short lines copied exactly from the samples that best show the voice.",
            "items": {"type": "string"},
        },
    },
    "required": ["summary", "sentence_style", "words_and_phrases_they_use", "things_they_never_do",
                 "punctuation_and_emoji", "example_lines"],
    "additionalProperties": False,
}

MIN_SAMPLE_WORDS = 80


def learn(brand: Brand, samples: str) -> str:
    if len(samples.split()) < MIN_SAMPLE_WORDS:
        raise ValueError(f"Paste at least {MIN_SAMPLE_WORDS} words of real writing so the voice is accurate.")

    (brand.folder / "voice_samples.txt").write_text(samples, encoding="utf-8")
    g = llm.structured(
        "You study how a specific person writes so other writers can match them. Describe only "
        "what you can see in the samples. Do not describe a generic 'friendly brand voice'.",
        f"These are real things {brand.get('owner') or 'the owner'} of {brand.name} wrote. Describe "
        "their voice precisely enough that someone could imitate it.\n\n" + samples,
        SCHEMA,
    )
    # Only keep example lines that really appear in the samples.
    examples = [line for line in g["example_lines"] if line.strip() and line.strip() in samples]

    md = "\n".join([
        g["summary"],
        f"Sentences: {g['sentence_style']}",
        f"Punctuation and emoji: {g['punctuation_and_emoji']}",
        "Words and phrases they use: " + ", ".join(g["words_and_phrases_they_use"]),
        "Things they never do: " + ", ".join(g["things_they_never_do"]),
        "Real lines they wrote:",
        *[f"> {line}" for line in examples],
    ])
    (brand.folder / "voice.md").write_text(md, encoding="utf-8")
    return md
