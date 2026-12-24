from ydl.logging_setup import redact


def test_redact_secrets_and_leave_ordinary_text() -> None:
    raw = "\n".join(
        [
            "downloading Nc6KKSv_Ljc",
            "Cookie: SID=abc; HSID=def",
            "Authorization: Bearer secret-token",
            "set-cookie: VISITOR=1",
            "cookie file must be mode 0600",
        ]
    )
    cleaned = redact(raw)
    assert "SID" not in cleaned
    assert "secret-token" not in cleaned
    assert "VISITOR" not in cleaned
    assert "Cookie: [redacted]" in cleaned
    assert "Authorization: [redacted]" in cleaned
    assert "downloading Nc6KKSv_Ljc" in cleaned
    assert "cookie file must be mode 0600" in cleaned
