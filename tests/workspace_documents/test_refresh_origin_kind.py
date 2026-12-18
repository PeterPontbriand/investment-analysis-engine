"""The origin kind of a refresh: a code that tells the starters apart, whatever name a client registered under."""

import pytest

from investment_analysis_engine.workspace.refresh_records import ORIGIN_API, ORIGIN_COMMAND_LINE, ORIGIN_SCHEDULE
from investment_analysis_engine.workspace_documents.refreshes import origin_kind_of


@pytest.mark.parametrize(
    ("origin", "kind"),
    [
        (ORIGIN_SCHEDULE, "schedule"),
        (ORIGIN_API, "api"),
        (ORIGIN_COMMAND_LINE, "command_line"),
        ("Investment Analysis Desktop", "client"),
        ("command line", "client"),
        ("Schedule", "client"),
    ],
)
def test_the_engines_own_words_name_their_kind_and_every_other_origin_is_a_client(origin: str, kind: str) -> None:
    assert origin_kind_of(origin) == kind
