"""Unit tests for DNS-pinned SSRF protection and bounded response decompression."""

from __future__ import annotations

import gzip
import io
import unittest
import urllib.error
import urllib.request
from email.message import Message
from typing import Any, List

from src.fetcher import (
    FetchError,
    HttpNotFoundError,
    SafeHttpFetcher,
    SSRFBlockedError,
    _decode_bounded_response,
    validate_and_resolve_fr_url,
)


class _FakeHttpResponse:
    def __init__(
        self,
        url: str,
        body: bytes,
        headers: OptionalDict = None,
    ) -> None:
        self._url = url
        self._stream = io.BytesIO(body)
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def geturl(self) -> str:
        return self._url

    def read(self, amt: int = -1) -> bytes:
        return self._stream.read(amt)

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


OptionalDict = Any


class TestFetcherSSRFAndBounds(unittest.TestCase):
    def test_allowlisted_official_hosts_pass_with_public_dns(self) -> None:
        def resolver(host: str, port: int) -> List[str]:
            return ["104.18.12.34"]

        for url in (
            "https://www.federalregister.gov/api/v1/documents.json",
            "https://federalregister.gov/api/v1/agencies.json",
        ):
            cleaned, host, ips = validate_and_resolve_fr_url(url, dns_resolver=resolver)
            self.assertEqual(cleaned, url)
            self.assertIn(host, ("www.federalregister.gov", "federalregister.gov"))
            self.assertEqual(ips, ["104.18.12.34"])

    def test_non_allowlisted_and_ssrf_urls_blocked(self) -> None:
        public_dns = lambda _h, _p: ["104.18.12.34"]  # noqa: E731
        blocked_urls = [
            "",
            "http://www.federalregister.gov/api/v1/documents.json",
            "https://www.govinfo.gov/content/pkg/test.pdf",
            "https://www.sec.gov/files/company_tickers.json",
            "https://evil.federalregister.gov.attacker.com/api",
            "https://user:pass@www.federalregister.gov/api/v1/documents.json",
            "https://www.federalregister.gov:8443/api/v1/documents.json",
            "https://127.0.0.1/api",
            "https://169.254.169.254/latest/meta-data/",
            "https://2130706433/api",
            "https://0x7f.0.0.1/api",
            "https://localhost/api",
            "https://metadata.google.internal/computeMetadata/v1/",
        ]
        for url in blocked_urls:
            with self.subTest(url=url):
                with self.assertRaises(SSRFBlockedError):
                    validate_and_resolve_fr_url(url, dns_resolver=public_dns)

    def test_private_dns_rebinding_blocked(self) -> None:
        for bad_ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "172.16.0.1", "::1"):
            with self.subTest(ip=bad_ip):
                with self.assertRaises(SSRFBlockedError):
                    validate_and_resolve_fr_url(
                        "https://www.federalregister.gov/api/v1/documents.json",
                        dns_resolver=lambda _h, _p, ip=bad_ip: [ip],
                    )

    def test_bounded_gzip_decompression_blocks_zip_bomb(self) -> None:
        raw = b"A" * 4096
        compressed = gzip.compress(raw)
        decoded = _decode_bounded_response(compressed, "gzip", max_bytes=8192)
        self.assertEqual(decoded, raw)
        with self.assertRaises(FetchError):
            _decode_bounded_response(compressed, "gzip", max_bytes=1024)

    def test_fetcher_retries_429_and_raises_404(self) -> None:
        sleeps: List[float] = []
        calls = {"count": 0}

        class _Opener:
            def open(self, req: urllib.request.Request, timeout: float = 10.0) -> Any:
                calls["count"] += 1
                if calls["count"] == 1:
                    hdrs = Message()
                    hdrs["Retry-After"] = "0.25"
                    raise urllib.error.HTTPError(
                        req.full_url, 429, "Too Many Requests", hdrs, None
                    )
                if "missing" in req.full_url:
                    raise urllib.error.HTTPError(
                        req.full_url, 404, "Not Found", Message(), None
                    )
                return _FakeHttpResponse(req.full_url, b'{"ok": true}')

        ticks = {"now": 100.0}

        def fake_clock() -> float:
            ticks["now"] += 1.0
            return ticks["now"]

        fetcher = SafeHttpFetcher(
            max_retries=2,
            dns_resolver=lambda _h, _p: ["104.18.12.34"],
            sleep_fn=sleeps.append,
            clock_fn=fake_clock,
            opener_factory=lambda: _Opener(),  # type: ignore[arg-type, return-value]
        )
        res = fetcher.get_json("https://www.federalregister.gov/api/v1/documents.json")
        self.assertEqual(res, {"ok": True})
        self.assertEqual(sleeps, [0.25])

        with self.assertRaises(HttpNotFoundError):
            fetcher.get_json(
                "https://www.federalregister.gov/api/v1/documents/missing.json"
            )


if __name__ == "__main__":
    unittest.main()
