"""The entry point of the start at login: it sets only the carried folder variables, then runs the command."""

import pytest

from investment_analysis_engine.cli_service_entry import carried_variables


def test_leading_set_options_become_variables_and_the_rest_is_the_command() -> None:
    variables, command = carried_variables(
        ["--set", "IAN_CONFIG_DIR=C:/c", "--set", "IAN_LOG_DIR=C:/l=x", "service", "run", "--set", "IAN_DATA_DIR=d"]
    )
    assert variables == {"IAN_CONFIG_DIR": "C:/c", "IAN_LOG_DIR": "C:/l=x"}
    assert command == ["service", "run", "--set", "IAN_DATA_DIR=d"]


@pytest.mark.parametrize("value", ["SEC_USER_AGENT=someone", "IAN_DATA_DIR", "PATH=/usr/bin"])
def test_a_variable_other_than_the_carried_folders_is_refused(value: str) -> None:
    with pytest.raises(ValueError, match="IAN_CONFIG_DIR"):
        carried_variables(["--set", value, "service", "run"])


def test_no_set_option_leaves_the_command_whole() -> None:
    assert carried_variables(["service", "run"]) == ({}, ["service", "run"])
