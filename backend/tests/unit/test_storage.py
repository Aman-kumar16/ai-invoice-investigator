import httpx
import pytest

from invoice_investigator.infrastructure import storage


@pytest.mark.parametrize(
    ("secret", "legacy", "expected_headers"),
    [
        ("sb_secret_fixture", None, {"apikey": "sb_secret_fixture"}),
        ("sb_secret_fixture", "legacy-fixture", {"apikey": "sb_secret_fixture"}),
        (
            "",
            "legacy-fixture",
            {"apikey": "legacy-fixture", "Authorization": "Bearer legacy-fixture"},
        ),
    ],
)
def test_private_pdf_read_uses_the_configured_key(monkeypatch, secret, legacy, expected_headers):
    # Exercise HTTP header selection, key precedence, and the private object URL.
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.invalid/")
    monkeypatch.setenv("INVOICE_STORAGE_BUCKET", "invoices")
    for name, value in (("SUPABASE_SECRET_KEY", secret), ("SUPABASE_SERVICE_ROLE_KEY", legacy)):
        monkeypatch.delenv(name, raising=False)
        if value is not None:
            monkeypatch.setenv(name, value)

    def handle(request):
        assert request.method == "GET"
        assert str(request.url) == (
            "https://storage.example.invalid/storage/v1/object/authenticated/invoices/sample.pdf"
        )
        actual = {
            name: request.headers[name]
            for name in ("apikey", "Authorization")
            if name in request.headers
        }
        assert actual == expected_headers
        return httpx.Response(200, content=b"%PDF-fixture")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(storage.httpx, "stream", client.stream)
        assert storage.read_pdf("sample.pdf") == b"%PDF-fixture"
