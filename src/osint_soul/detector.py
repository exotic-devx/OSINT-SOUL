"""Automatic input type detection and normalization."""

from __future__ import annotations

import re

from .models import DetectionResult, InputType, ToolId

# RFC-inspired practical email regex (strict enough to avoid false matches)
_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

# Permissive phone pattern before phonenumbers validation
_PHONE_CHARS_RE = re.compile(r"^\+?[\d\s().\-]{7,24}$")

# Practical cross-platform username pattern
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{1,48}$")


def normalize_phone_text(raw: str) -> str:
    """Keep leading + and digits only."""
    cleaned = raw.strip()
    has_plus = cleaned.startswith("+") or cleaned.startswith("00")
    digits = re.sub(r"\D", "", cleaned)
    if cleaned.startswith("00") and len(digits) > 2:
        digits = digits[2:]
    return f"+{digits}" if has_plus and digits else digits


def _validate_phone_with_lib(candidate: str) -> tuple[bool, str]:
    """Validate and format a phone number with phonenumbers if installed."""
    try:
        import phonenumbers  # type: ignore[import-untyped]
    except Exception:
        return False, candidate

    try:
        if candidate.startswith("+"):
            parsed = phonenumbers.parse(candidate, None)
            if phonenumbers.is_possible_number(parsed):
                formatted = phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.E164
                )
                return True, formatted
        # Also allow numbers with >= 10 digits if they look strictly international
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 15:
            parsed = phonenumbers.parse(f"+{digits}", None)
            if phonenumbers.is_valid_number(parsed):
                formatted = phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.E164
                )
                return True, formatted
    except Exception:
        return False, candidate
    return False, candidate


def detect_input(raw_input: str) -> DetectionResult:
    """Classify a user query into EMAIL, PHONE, USERNAME, or UNKNOWN."""
    raw = (raw_input or "").strip()
    if not raw:
        return DetectionResult(
            raw_query="",
            normalized_query="",
            detected_type=InputType.UNKNOWN,
            confidence="low",
            reason="Enter a username, email address, or phone number.",
            recommended_module=None,
        )

    # 1. Strip accidental leading '@' for handles only after checking email
    if "@" in raw and not raw.startswith("@"):
        if _EMAIL_RE.match(raw):
            return DetectionResult(
                raw_query=raw,
                normalized_query=raw.lower(),
                detected_type=InputType.EMAIL,
                confidence="high",
                reason="Valid email format detected — routed to Holehe.",
                recommended_module=ToolId.HOLEHE,
            )
        return DetectionResult(
            raw_query=raw,
            normalized_query=raw,
            detected_type=InputType.UNKNOWN,
            confidence="low",
            reason="Contains '@' but does not match a valid email address.",
            recommended_module=None,
        )

    # 2. Phone number detection (prioritize before numeric usernames)
    if _PHONE_CHARS_RE.match(raw):
        digits = re.sub(r"\D", "", raw)
        has_intl_prefix = raw.startswith("+") or raw.startswith("00")
        has_separators = bool(re.search(r"[\s().\-]", raw))
        normalized = normalize_phone_text(raw)

        lib_ok, e164 = _validate_phone_with_lib(normalized)
        if lib_ok:
            return DetectionResult(
                raw_query=raw,
                normalized_query=e164,
                detected_type=InputType.PHONE,
                confidence="high",
                reason=f"Phone number validated as {e164} — routed to PhoneInfoga.",
                recommended_module=ToolId.PHONEINFOGA,
            )

        if has_intl_prefix and 7 <= len(digits) <= 15:
            return DetectionResult(
                raw_query=raw,
                normalized_query=normalized,
                detected_type=InputType.PHONE,
                confidence="high",
                reason="International phone prefix detected — routed to PhoneInfoga.",
                recommended_module=ToolId.PHONEINFOGA,
            )

        if (has_separators and 7 <= len(digits) <= 15) or (raw.isdigit() and 10 <= len(digits) <= 15):
            return DetectionResult(
                raw_query=raw,
                normalized_query=normalized,
                detected_type=InputType.PHONE,
                confidence="medium",
                reason="Numeric phone pattern detected — include country code (e.g. +1) for best accuracy.",
                recommended_module=ToolId.PHONEINFOGA,
            )

    # 3. Username detection (allow leading '@' handle shorthand)
    handle = raw[1:] if raw.startswith("@") else raw
    if _USERNAME_RE.match(handle):
        return DetectionResult(
            raw_query=raw,
            normalized_query=handle,
            detected_type=InputType.USERNAME,
            confidence="high" if not raw.isdigit() else "medium",
            reason="Username handle detected — routed to Sherlock.",
            recommended_module=ToolId.SHERLOCK,
        )

    # 4. Fallback for ambiguous strings with spaces or unusual characters
    if " " not in raw and len(raw) >= 2:
        return DetectionResult(
            raw_query=raw,
            normalized_query=raw,
            detected_type=InputType.USERNAME,
            confidence="low",
            reason="Non-standard format; treating as username candidate. You can select a module manually.",
            recommended_module=ToolId.SHERLOCK,
        )

    return DetectionResult(
        raw_query=raw,
        normalized_query=raw,
        detected_type=InputType.UNKNOWN,
        confidence="low",
        reason="Could not classify input automatically. Choose a module manually or refine your query.",
        recommended_module=None,
    )
