"""Resend answers 429 when a list is sent faster than its rate limit. Those recipients should be retried, not dropped."""
import io
import ssl
import urllib.error
from email.message import EmailMessage

import pytest

from marketing_ai import mailer


class _Resp:
    def __init__(self, body=b'{"id": "abc"}'):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _msg():
    m = EmailMessage()
    m["From"] = "a@example.com"
    m["To"] = "b@example.com"
    m["Subject"] = "Hi"
    m.set_content("Hello")
    return m


def _err(code, retry_after=None):
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    return urllib.error.HTTPError("https://api.resend.com/emails", code, "x", headers, io.BytesIO(b"slow down"))


@pytest.fixture
def waits(monkeypatch):
    slept = []
    monkeypatch.setattr(mailer, "_sleep", slept.append)
    return slept


def test_429_is_retried_after_waiting(monkeypatch, waits):
    calls = []

    def fake(req, timeout, context):
        calls.append(1)
        if len(calls) < 3:
            raise _err(429, "2")
        return _Resp()

    monkeypatch.setattr("urllib.request.urlopen", fake)
    assert mailer._resend_api(_msg(), "key", ssl.create_default_context()) == {"id": "abc"}
    assert len(calls) == 3
    assert waits == [2.0, 2.0]


def test_429_gives_up_after_the_retries(monkeypatch, waits):
    calls = []

    def fake(req, timeout, context):
        calls.append(1)
        raise _err(429, "1")

    monkeypatch.setattr("urllib.request.urlopen", fake)
    with pytest.raises(RuntimeError, match="Resend said 429"):
        mailer._resend_api(_msg(), "key", ssl.create_default_context())
    assert len(calls) == mailer.RESEND_429_TRIES + 1


def test_other_errors_are_not_retried(monkeypatch, waits):
    calls = []

    def fake(req, timeout, context):
        calls.append(1)
        raise _err(422)

    monkeypatch.setattr("urllib.request.urlopen", fake)
    with pytest.raises(RuntimeError, match="Resend said 422"):
        mailer._resend_api(_msg(), "key", ssl.create_default_context())
    assert len(calls) == 1 and waits == []


def test_retry_after_is_capped_and_has_a_default():
    assert mailer._retry_after("60") == 5.0
    assert mailer._retry_after("0") == 0.5
    assert mailer._retry_after(None) == 1.0
    assert mailer._retry_after("soon") == 1.0
