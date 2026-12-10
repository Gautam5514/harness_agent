"""Verifying Neon Auth (Managed Better Auth) JWTs.

The dashboard signs the coach in with Neon Auth, gets a JWT with authClient.token(),
and sends it as `Authorization: Bearer <jwt>`. Tokens are EdDSA, expire after
15 minutes, and have iss == aud == the origin of NEON_AUTH_BASE_URL.
"""

import os
import threading
from urllib.parse import urlsplit

import jwt


class AuthError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.status = status


class Verifier:
    def __init__(self, jwks_url=None, base_url=None, jwks_client=None):
        # read lazily: the app may load its env files after creating the Verifier
        self._base_url, self._jwks_url = base_url, jwks_url
        self._client = jwks_client
        self._lock = threading.Lock()

    @property
    def issuer(self):
        parts = urlsplit(self._base_url or os.environ.get("NEON_AUTH_BASE_URL", ""))
        return f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""

    def _jwks(self):
        with self._lock:
            if self._client is None:
                url = self._jwks_url or os.environ.get("NEON_AUTH_JWKS_URL", "")
                if not url or not self.issuer:
                    raise AuthError("Sign-in is not configured on the server.", 503)
                # caches keys; refetches when an unknown kid shows up (key rotation)
                self._client = jwt.PyJWKClient(url, cache_keys=True, lifespan=3600, timeout=10)
            return self._client

    def verify(self, token):
        """-> claims dict, or raises AuthError. Checks signature, expiry, iss and aud."""
        if not token or token.count(".") != 2 or len(token) > 8192:
            raise AuthError("Missing or malformed sign-in token.")
        try:
            key = self._jwks().get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["EdDSA"], issuer=self.issuer,
                                audience=self.issuer, leeway=30,
                                options={"require": ["exp", "iat", "sub", "iss", "aud"]})
        except AuthError:
            raise
        except jwt.ExpiredSignatureError:
            raise AuthError("Your session expired. Please sign in again.") from None
        except (jwt.PyJWKClientError, jwt.InvalidTokenError):
            raise AuthError("Invalid sign-in token.") from None
        if claims.get("banned"):
            raise AuthError("This account is suspended.", 403)
        if not claims.get("email"):
            raise AuthError("Your account has no email address.", 403)
        return claims
