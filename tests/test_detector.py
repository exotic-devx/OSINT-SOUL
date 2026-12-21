"""Unit tests for automatic input detection and normalization."""

from __future__ import annotations

from osint_soul.detector import detect_input
from osint_soul.models import InputType, ToolId


def test_empty_input():
    det = detect_input("   ")
    assert det.detected_type == InputType.UNKNOWN
    assert det.recommended_module is None


def test_email_detection():
    det = detect_input("Alice.Smith+osint@Example.COM")
    assert det.detected_type == InputType.EMAIL
    assert det.normalized_query == "alice.smith+osint@example.com"
    assert det.recommended_module == ToolId.HOLEHE
    assert det.confidence == "high"


def test_invalid_email_rejected():
    det = detect_input("alice@localhost")
    assert det.detected_type == InputType.UNKNOWN
    assert det.recommended_module is None


def test_phone_detection_international():
    det = detect_input("+1 (415) 555-2671")
    assert det.detected_type == InputType.PHONE
    assert det.normalized_query == "+14155552671"
    assert det.recommended_module == ToolId.PHONEINFOGA


def test_phone_detection_double_zero_prefix():
    det = detect_input("0039 02 1234 5678")
    assert det.detected_type == InputType.PHONE
    assert det.normalized_query == "+390212345678"
    assert det.recommended_module == ToolId.PHONEINFOGA


def test_username_detection_plain_and_handle():
    det1 = detect_input("octocat")
    assert det1.detected_type == InputType.USERNAME
    assert det1.normalized_query == "octocat"
    assert det1.recommended_module == ToolId.SHERLOCK

    det2 = detect_input("@torvalds")
    assert det2.detected_type == InputType.USERNAME
    assert det2.normalized_query == "torvalds"
    assert det2.recommended_module == ToolId.SHERLOCK


def test_unknown_sentence():
    det = detect_input("hello world this is invalid")
    assert det.detected_type == InputType.UNKNOWN
    assert det.recommended_module is None
