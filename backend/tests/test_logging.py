import logging

from app.core.logging import RedactSecretsFilter, redact


def test_redacts_telegram_token():
    text = "failed: https://api.telegram.org/bot1234567890:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsawZ/getMe"
    assert "AAHdq" not in redact(text)
    assert "[REDACTED]" in redact(text)


def test_redacts_provider_keys():
    assert "[REDACTED]" in redact("key sk-proj-abcdefghijklmnopqrstuvwx")
    assert "[REDACTED]" in redact("key AIzaSyA1234567890abcdefghijklmnopqrstu")


def test_plain_text_unchanged():
    assert redact("hello world 12345") == "hello world 12345"


def test_filter_rewrites_log_record():
    record = logging.LogRecord(
        "t", logging.INFO, __file__, 1, "token %s", ("sk-abcdefghijklmnopqrstu",), None
    )
    RedactSecretsFilter().filter(record)
    assert "sk-abc" not in record.getMessage()
