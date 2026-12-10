"""Offline tests: JWT verification rules, bot command parsing, message formatting."""

import time
import unittest

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from harness import bot as botlogic
from harness.auth import AuthError, Verifier
from harness.tasks.findings import Report, keep
from harness.telegram import split, valid_token

ISS = "https://auth.example.test"


class FakeJWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


class Verify(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.v = Verifier(base_url=ISS + "/neondb/auth", jwks_client=FakeJWKS(self.private.public_key()))

    def token(self, **over):
        now = int(time.time())
        claims = {"sub": "u1", "email": "a@b.co", "iss": ISS, "aud": ISS, "iat": now,
                  "exp": now + 600, "banned": False, **over}
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, self.private, algorithm="EdDSA")

    def test_valid(self):
        self.assertEqual(self.v.verify(self.token())["sub"], "u1")

    def test_settings_are_read_when_first_used_not_at_startup(self):
        # regression: under uvicorn the Verifier is built before env files load
        from unittest import mock
        with mock.patch.dict("os.environ", {"NEON_AUTH_BASE_URL": "", "NEON_AUTH_JWKS_URL": ""}):
            late = Verifier(jwks_client=FakeJWKS(self.private.public_key()))
            with self.assertRaises(AuthError):
                late.verify(self.token())
        with mock.patch.dict("os.environ", {"NEON_AUTH_BASE_URL": ISS + "/neondb/auth"}):
            self.assertEqual(late.verify(self.token())["sub"], "u1")

    def test_rejections(self):
        other = Ed25519PrivateKey.generate()
        now = int(time.time())
        cases = {
            "expired": self.token(exp=now - 3600, iat=now - 4000),
            "wrong issuer": self.token(iss="https://evil.test"),
            "wrong audience": self.token(aud="https://other.test"),
            "no sub": self.token(sub=None),
            "other key": jwt.encode({"sub": "u1", "email": "a@b.co", "iss": ISS, "aud": ISS,
                                     "iat": now, "exp": now + 600}, other, algorithm="EdDSA"),
            "alg none": jwt.encode({"sub": "u1", "email": "a@b.co", "iss": ISS, "aud": ISS,
                                    "iat": now, "exp": now + 600}, None, algorithm="none"),
            "hs256 with public key": "x.y.z",
            "garbage": "not-a-token",
            "empty": "",
        }
        for name, token in cases.items():
            with self.subTest(name), self.assertRaises(AuthError):
                self.v.verify(token)
        with self.assertRaises(AuthError) as banned:
            self.v.verify(self.token(banned=True))
        self.assertEqual(banned.exception.status, 403)


class Commands(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(botlogic.parse("Is 75 Hard dying?"), ("question", {"text": "Is 75 Hard dying?"}))
        self.assertEqual(botlogic.parse("/brief"), ("brief", {"days": 7}))
        self.assertEqual(botlogic.parse("/brief 30"), ("brief", {"days": 30}))
        self.assertEqual(botlogic.parse("/brief 999"), ("brief", {"days": 90}))
        self.assertEqual(botlogic.parse("/brief abc"), ("brief", {"days": 7}))
        self.assertEqual(botlogic.parse("/competitor fittr.com"), ("competitor", {"target": "fittr.com"}))
        self.assertEqual(botlogic.parse("/status@MyBot"), ("status", None))
        self.assertEqual(botlogic.parse("/rm -rf"), ("help", None))

    def test_pairing_codes(self):
        codes = {botlogic.new_pairing_code() for _ in range(200)}
        self.assertEqual(len(codes), 200)
        self.assertTrue(all(len(c) == 8 and set(c) <= set(botlogic.PAIR_ALPHABET) for c in codes))

    def test_result_text_escapes_web_content(self):
        evil = {"kind": "trend", "title": "<b>x</b><script>", "detail": "", "why_it_matters": "",
                "source_url": 'https://a.io/"><a href="javascript:alert(1)', "source_date": "",
                "confidence": "low"}
        report = Report("question", "Q <i>", "Sum & more", ["Do <this>"], keep([evil]))
        text = botlogic.result_text(report, 0.123)
        self.assertNotIn("<script>", text)
        self.assertNotIn('"><a', text)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertIn("(unconfirmed)", text)
        self.assertIn("$0.12", text)

    def test_split_and_token_format(self):
        parts = split("line\n" * 2000)
        self.assertTrue(all(len(p) <= 4096 for p in parts))
        self.assertEqual("".join(parts).count("line"), 2000)
        self.assertTrue(all(len(p) <= 4096 for p in split("x" * 10000)))
        self.assertTrue(valid_token("123456789:" + "A" * 35))
        self.assertFalse(valid_token("123:abc"))
        self.assertFalse(valid_token("123456789:" + "A" * 35 + "/../x"))


if __name__ == "__main__":
    unittest.main()
