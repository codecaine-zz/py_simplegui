#!/usr/bin/env python3
"""Zero-dependency JSON Web Token (JWT) decoder, claim analyzer & inspector."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI


def _b64url_decode(segment: str) -> bytes:
    padded = segment.replace("-", "+").replace("_", "/")
    pad_len = (-len(padded)) % 4
    if pad_len:
        padded += "=" * pad_len
    return base64.b64decode(padded)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _verify_hmac(parts: list[str], alg: str, secret: str) -> bool | None:
    hash_map = {
        "HS256": hashlib.sha256,
        "HS384": hashlib.sha384,
        "HS512": hashlib.sha512,
    }
    digest_cls = hash_map.get(alg.upper())
    if digest_cls is None or len(parts) < 3:
        return None
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(secret.encode("utf-8"), signing_input, digest_cls).digest())
    return hmac.compare_digest(expected_sig, parts[2])


def _format_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("jwt_cli", "1.0.0").setDescription(
        "Zero-dependency JSON Web Token (JWT) decoder, claim analyzer & inspector"
    )
    app.addFlagString("token", "t", "", "JWT token string to decode")
    app.addFlagBool("json", "j", False, "Output decoded JWT object as JSON")
    app.addFlagString("secret", "s", "", "Optional HMAC secret to verify HS256/HS384/HS512 signature")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    token = app.getFlagString("token") or (pos_args[0] if pos_args else "")
    if not token:
        token = app.prompt("Enter JWT token:")

    if not token or len(token.split(".")) < 2:
        app.alert(
            AlertKind.CAUTION,
            "Invalid Format",
            "A valid JWT must have at least 2 dot-separated segments (header.payload).",
        )
        return 1

    parts = token.strip().split(".")
    try:
        header: dict[str, Any] = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    except Exception as exc:
        app.alert(
            AlertKind.CAUTION,
            "Header Parse Error",
            f"Failed decoding JWT header: {exc}",
        )
        return 1

    try:
        payload: dict[str, Any] = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:
        app.alert(
            AlertKind.CAUTION,
            "Payload Parse Error",
            f"Failed decoding JWT payload: {exc}",
        )
        return 1

    signature = parts[2] if len(parts) > 2 else ""
    alg = str(header.get("alg") or "none")

    exp_status = "No expiration claim"
    is_expired = False
    exp_val = payload.get("exp")
    if isinstance(exp_val, (int, float)) and not isinstance(exp_val, bool):
        exp_iso = _format_iso(float(exp_val))
        now_ts = datetime.now(tz=timezone.utc).timestamp()
        diff_sec = round(float(exp_val) - now_ts)
        if diff_sec < 0:
            is_expired = True
            ago_sec = abs(diff_sec)
            exp_status = f"{Ansi.red('EXPIRED')} ({exp_iso} - {ago_sec}s ago)"
        else:
            minutes = diff_sec // 60
            hrs = minutes // 60
            hrs_prefix = f"{hrs}h " if hrs > 0 else ""
            exp_status = (
                f"{Ansi.green('VALID')} (Expires in {hrs_prefix}{minutes % 60}m "
                f"{diff_sec % 60}s - {exp_iso})"
            )

    secret = app.getFlagString("secret")
    sig_verified: bool | None = _verify_hmac(parts, alg, secret) if secret else None

    if app.getFlagBool("json"):
        out_obj: dict[str, Any] = {
            "header": header,
            "payload": payload,
            "signaturePresent": bool(signature),
            "isExpired": is_expired,
            "algorithm": header.get("alg") or "unknown",
        }
        if sig_verified is not None:
            out_obj["signatureValid"] = sig_verified
        app.output(out_obj)
        return 0

    app.banner(
        "JWT Token Inspector",
        f"Algorithm: {alg} | Status: {Ansi.red('EXPIRED') if is_expired else Ansi.green('ACTIVE')}",
    )
    app.panel("JWT Header", app.jsonHighlight(json.dumps(header, indent=2)))
    app.panel("JWT Payload Claims", app.jsonHighlight(json.dumps(payload, indent=2)))

    metadata: dict[str, str] = {
        "Algorithm (alg)": alg,
        "Token Type (typ)": str(header.get("typ") or "JWT"),
        "Expiration Status": exp_status,
    }
    if payload.get("iat"):
        metadata["Issued At (iat)"] = _format_iso(float(payload["iat"]))
    if payload.get("nbf"):
        metadata["Not Before (nbf)"] = _format_iso(float(payload["nbf"]))
    if payload.get("iss"):
        metadata["Issuer (iss)"] = str(payload["iss"])
    if payload.get("sub"):
        metadata["Subject (sub)"] = str(payload["sub"])
    if payload.get("aud"):
        metadata["Audience (aud)"] = str(payload["aud"])
    metadata["Signature"] = (
        f"{signature[:16]}... ({len(signature)} chars)" if signature else "None"
    )
    if sig_verified is True:
        metadata["Signature Verification"] = Ansi.green("VALID")
    elif sig_verified is False:
        metadata["Signature Verification"] = Ansi.red("INVALID")

    app.println(Ansi.bold("Claims Summary:"))
    app.printKv(metadata)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
