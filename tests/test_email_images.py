"""Images on a newsletter draft go out as attachments, with a size limit."""
import base64
import json

from marketing_ai import brand, images, mailer, store
from tests.test_growth import env  # noqa: F401  (same temp data dirs and sender settings)

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 100


def newsletter_with_image():
    b = brand.load("ravenmark")
    mailer.save_contacts(b, "fan@example.com, Sam", "")
    store.add_drafts("ravenmark", "newsletter", "t", [{"kind": "newsletter", "title": "December news",
                                                      "body": "Hi {first_name}, here is our month."}])
    d = store.list_drafts(client="ravenmark")[0]
    images.add(d, PNG)
    return store.get(d["id"]), b


def test_newsletter_images_are_attached(env):  # noqa: F811
    d, b = newsletter_with_image()
    assert mailer.blockers(d, b) == []
    log = mailer.send_draft(d, b)
    assert log["sent"] == 1
    (eml,) = list(mailer.OUTBOX.glob("*.eml"))
    from email import message_from_bytes, policy
    m = message_from_bytes(eml.read_bytes(), policy=policy.default)
    (a,) = list(m.iter_attachments())
    assert a.get_filename() == "image-1.png" and a.get_content_type() == "image/png" and a.get_content() == PNG
    assert "Hi Sam" in m.get_body(("plain",)).get_content()


def test_too_many_megabytes_blocks_the_send(env, monkeypatch):  # noqa: F811
    d, b = newsletter_with_image()
    monkeypatch.setattr(mailer, "MAX_ATTACH_BYTES", 50)
    assert any("MB" in p for p in mailer.blockers(d, b))


def test_resend_payload_carries_attachments(env, monkeypatch):  # noqa: F811
    d, b = newsletter_with_image()
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    def fake_urlopen(req, timeout=None, context=None):
        sent.update(json.loads(req.data))
        return Resp()

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    mailer._resend_api(mailer.build(d, b, "fan@example.com", "Sam"), "key", None)
    (att,) = sent["attachments"]
    assert att["filename"] == "image-1.png" and base64.b64decode(att["content"]) == PNG
    assert "Hi Sam" in sent["text"]
