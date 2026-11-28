"""Pinned-key RS256 verifier. No JWT-controlled key URLs or role mapping."""
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid5, NAMESPACE_URL
import httpx
from .auth import Identity

ACCOUNTS_URL = "https://foundathyon.com/services/accounts"


class IdentityMapper(Protocol):
    def resolve(self, issuer: str, audience: str, subject: str) -> Identity | None: ...


class LocalStudentMapper:
    """Temporary local mapping, never grants teacher based on provider claims."""
    synthetic = True

    def resolve(self, issuer, audience, subject):
        internal = str(uuid5(NAMESPACE_URL, repr((issuer, audience, subject))))
        return Identity(subject, internal, "student", True, frozenset({"practice"}))


class FoundathyonAuthenticator:
    def __init__(self, settings, mapper=None, client=None):
        if not all((settings.foundathyon_audience, settings.foundathyon_issuer, settings.foundathyon_public_key)):
            raise ValueError("Foundathyon audience, confirmed issuer and public key are required")
        try:
            import jwt
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
        except ImportError as exc:
            raise ValueError("Install backend requirements with PyJWT crypto support") from exc
        try:
            key = load_pem_public_key(settings.foundathyon_public_key.encode())
            if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
                raise ValueError()
        except (ValueError, TypeError) as exc:
            raise ValueError("A valid RSA public key of at least 2048 bits is required") from exc
        self.jwt = jwt
        self.key = key
        self.audience = settings.foundathyon_audience
        self.issuer = settings.foundathyon_issuer
        self.mapper = mapper or LocalStudentMapper()
        self.client = client

    def authenticate(self, token):
        if not isinstance(token, str) or len(token) > 16384:
            return None
        try:
            claims = self.jwt.decode(token, self.key, algorithms=["RS256"], audience=self.audience,
                issuer=self.issuer, options={"require": ["exp", "sub", "aud", "iss", "role"]})
            if not isinstance(claims["sub"], str) or not claims["sub"].strip():
                return None
            if type(claims["exp"]) not in (int, float) or not isinstance(claims["role"], str):
                return None
            # Confirm access-token purpose using the documented provider endpoint.
            # This is required until the access/refresh distinguishing claim is verified.
            if self.client is None:
                with httpx.Client(timeout=5, follow_redirects=False) as client:
                    response = client.get(ACCOUNTS_URL + "/api/v1/validate-access", headers={"Authorization": "Bearer " + token})
            else:
                response = self.client.get(ACCOUNTS_URL + "/api/v1/validate-access", headers={"Authorization": "Bearer " + token})
            if response.status_code != 200 or response.json().get("data", {}).get("is_valid") is not True:
                return None
            identity = self.mapper.resolve(self.issuer, self.audience, claims["sub"])
            if identity is None or identity.external_id != claims["sub"] or not identity.verified:
                return None
            if identity.role not in {"student", "teacher"} or not identity.internal_id:
                return None
            return identity
        except (self.jwt.PyJWTError, httpx.HTTPError, ValueError, TypeError, AttributeError):
            return None
