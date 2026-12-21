"""Unit tests for Sherlock, Holehe, and PhoneInfoga output parsers."""

from __future__ import annotations

from osint_soul.models import ResultStatus
from osint_soul.tools.holehe_tool import parse_holehe_line
from osint_soul.tools.phoneinfoga_tool import collect_local_phone_metadata, parse_phoneinfoga_output
from osint_soul.tools.sherlock_tool import parse_sherlock_line


def test_parse_sherlock_found_and_not_found():
    found = parse_sherlock_line("[+] GitHub: https://github.com/octocat")
    assert found is not None
    assert found.platform == "GitHub"
    assert found.status == ResultStatus.FOUND.value
    assert found.url == "https://github.com/octocat"

    ansi_found = parse_sherlock_line("\x1b[32m[+]\x1b[0m Reddit: https://www.reddit.com/user/octocat")
    assert ansi_found is not None
    assert ansi_found.platform == "Reddit"
    assert ansi_found.status == ResultStatus.FOUND.value

    not_found = parse_sherlock_line("[-] Behance: Not Found!")
    assert not_found is not None
    assert not_found.status == ResultStatus.NOT_FOUND.value


def test_parse_holehe_lines_and_ignore_legend():
    used = parse_holehe_line("[+] github.com")
    assert used is not None
    assert used.platform == "github.com"
    assert used.status == ResultStatus.FOUND.value
    assert used.url == "https://github.com"

    unused = parse_holehe_line("[-] twitter.com")
    assert unused is not None
    assert unused.status == ResultStatus.NOT_FOUND.value

    limited = parse_holehe_line("[x] instagram.com")
    assert limited is not None
    assert limited.status == ResultStatus.RATE_LIMITED.value

    legend = parse_holehe_line("[+] Email used, [-] Email not used, [x] Rate limit")
    assert legend is None


def test_parse_phoneinfoga_text_and_json():
    text_rows = parse_phoneinfoga_output(
        [
            "Results for local",
            "International: +1 415-555-2671",
            "Country: US",
            "Results for googlesearch",
            "Social footprint: https://example.com/search?q=14155552671",
        ]
    )
    assert len(text_rows) == 3
    assert text_rows[2].status == ResultStatus.FOUND.value
    assert text_rows[2].url.startswith("https://example.com")

    json_rows = parse_phoneinfoga_output(['{"valid": true, "country": "US", "link": "https://example.org"}'])
    assert any(r.platform == "country" and r.details == "US" for r in json_rows)
    assert any(r.status == ResultStatus.FOUND.value and r.url == "https://example.org" for r in json_rows)


def test_local_phone_metadata():
    rows = collect_local_phone_metadata("+14155552671")
    assert rows
    assert all(r.source_tool == "phonenumbers (local)" for r in rows)
    assert any("US" in r.details for r in rows)
