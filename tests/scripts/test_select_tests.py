"""Tests for the test selection that the fast check uses."""

from __future__ import annotations

from scripts.select_tests import ALL, MAXIMUM_FILES, dotted_name, mentions, select

TESTS = {
    "tests/data/test_cached_client.py": "from investment_analysis_engine.data.cached_client import CachedClient",
    "tests/data/test_other.py": "from investment_analysis_engine.data import base_client",
    "tests/analysis/test_momentum.py": "uses tests/_helper_fakes and _helper_fakes",
    "tests/scripts/test_docs.py": "reads AGENTS.md and notes.toml",
}


def test_dotted_name_drops_the_suffix_and_the_package_initializer() -> None:
    module = dotted_name("investment_analysis_engine/data/base_client.py")
    assert module == "investment_analysis_engine.data.base_client"
    assert dotted_name("investment_analysis_engine/data/__init__.py") == "investment_analysis_engine.data"


def test_mentions_matches_whole_names_only() -> None:
    assert mentions("import a.b.c", "a.b.c")
    assert not mentions("import a.b.cd", "a.b.c")
    assert not mentions("import xa.b.c", "a.b.c")


def test_a_changed_module_selects_the_tests_that_name_it() -> None:
    assert select(["investment_analysis_engine/data/cached_client.py"], TESTS) == ["tests/data/test_cached_client.py"]


def test_a_changed_module_selects_a_test_that_imports_it_from_its_package() -> None:
    assert select(["investment_analysis_engine/data/base_client.py"], TESTS) == ["tests/data/test_other.py"]


def test_a_changed_module_selects_its_mirror_test_file() -> None:
    assert select(["investment_analysis_engine/data/mirror.py"], {"tests/data/test_mirror.py": ""}) == [
        "tests/data/test_mirror.py"
    ]


def test_a_changed_test_file_selects_itself() -> None:
    assert select(["tests/data/test_other.py"], TESTS) == ["tests/data/test_other.py"]


def test_a_changed_helper_selects_the_tests_that_name_it() -> None:
    assert select(["tests/_helper_fakes.py"], TESTS) == ["tests/analysis/test_momentum.py"]


def test_a_changed_conftest_selects_the_tests_in_its_folder() -> None:
    assert select(["tests/data/conftest.py"], TESTS) == ["tests/data/test_cached_client.py", "tests/data/test_other.py"]


def test_another_file_selects_the_tests_that_name_its_base_name() -> None:
    assert select(["AGENTS.md"], TESTS) == ["tests/scripts/test_docs.py"]


def test_a_change_with_no_matching_test_selects_nothing() -> None:
    assert select(["docs/unrelated.md"], TESTS) == []


def test_a_dependency_change_selects_everything() -> None:
    assert select(["uv.lock"], TESTS) == [ALL]
    assert select(["tests/conftest.py"], TESTS) == [ALL]


def test_a_very_large_selection_selects_everything() -> None:
    many = {f"tests/test_{number}.py": "AGENTS.md" for number in range(MAXIMUM_FILES + 1)}
    assert select(["AGENTS.md"], many) == [ALL]
