"""The diagnostic report's scrubbing, its log tail and its folder names."""

from pathlib import Path

import pytest

from investment_analysis_engine.application.diagnostics import (
    EMAIL_MASK,
    LOG_LINES_LIMIT,
    NAME_MASK,
    TOKEN_MASK,
    log_tail,
    scrub,
    shorten_home,
)


def test_a_bearer_token_the_credential_an_email_and_a_name_are_each_replaced() -> None:
    line = "Authorization: Bearer ian_abc123 credential=secret-9 mail=ada@example.test by Ada Lovelace"
    cleaned = scrub(line, credential="secret-9", names=["Ada Lovelace"])
    assert cleaned == f"Authorization: Bearer {TOKEN_MASK} credential={TOKEN_MASK} mail={EMAIL_MASK} by {NAME_MASK}"


def test_a_name_matches_whole_and_without_regard_to_case_and_never_inside_a_longer_word() -> None:
    assert scrub("ADA LOVELACE and ada lovelace", credential=None, names=["Ada Lovelace"]) == (
        f"{NAME_MASK} and {NAME_MASK}"
    )
    assert scrub("Alert Alfred", credential=None, names=["Al"]) == "Alert Alfred"
    assert scrub("a . b", credential=None, names=["", "x"]) == "a . b"


def test_a_name_with_regular_expression_characters_is_matched_literally() -> None:
    assert scrub("see A.B (c) here", credential=None, names=["A.B (c)"]) == f"see {NAME_MASK} here"
    assert scrub("see AxB (c) here", credential=None, names=["A.B (c)"]) == "see AxB (c) here"


def test_the_log_tail_keeps_the_last_lines_oldest_first(tmp_path: Path) -> None:
    log = tmp_path / "app.log"
    log.write_text("".join(f"line {number}\n" for number in range(LOG_LINES_LIMIT + 5)), encoding="utf-8")
    tail = log_tail(log)
    assert len(tail) == LOG_LINES_LIMIT
    assert tail[0] == "line 5"
    assert tail[-1] == f"line {LOG_LINES_LIMIT + 4}"
    assert log_tail(tmp_path / "missing.log") == ()


def test_a_log_with_bytes_that_are_not_text_still_reads(tmp_path: Path) -> None:
    log = tmp_path / "app.log"
    log.write_bytes(b"ok \xff\xfe line\r\n")
    assert log_tail(log) == ("ok �� line",)


def test_a_folder_under_the_home_folder_is_written_with_a_tilde(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: tmp_path))
    assert shorten_home(tmp_path / "ian" / "config") == "~" + str(Path("/ian/config"))
    assert shorten_home("/elsewhere/config") == "/elsewhere/config"
