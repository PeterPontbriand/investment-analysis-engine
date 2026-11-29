"""The company details: cleaning of Yahoo metadata, emptiness and the stored JSON payload."""

import pytest

from investment_analysis_engine.data.company_about import (
    COMPANY_ABOUT_SCHEMA_VERSION,
    ChiefExecutive,
    CompanyAbout,
    clean_company_about,
    clean_text,
    company_about_from_payload,
    company_about_payload,
)

_FULL: dict[object, object] = {
    "longBusinessSummary": "  Makes   drinks.\r\n\r\nSells  them.  ",
    "website": "https://www.example.com",
    "country": " United  States ",
    "fullTimeEmployees": 79100,
    "companyOfficers": [
        {"name": "A. Person", "title": "Chief Financial Officer"},
        {"name": "  J.  Quincey ", "title": "Chairman  &  CEO"},
    ],
    "industry": "Beverages - Non-Alcoholic",
}


def test_schema_version_is_one() -> None:
    assert COMPANY_ABOUT_SCHEMA_VERSION == 1


def test_full_mapping_is_cleaned() -> None:
    about = clean_company_about(_FULL)
    assert about == CompanyAbout(
        description="Makes drinks.\n\nSells them.",
        website="https://www.example.com",
        country="United States",
        employees=79100,
        chief_executive=ChiefExecutive(name="J. Quincey", title="Chairman & CEO"),
        industry="Beverages - Non-Alcoholic",
    )
    assert not about.is_empty


def test_mapping_lacking_every_key_is_empty() -> None:
    about = clean_company_about({})
    assert about == CompanyAbout(None, None, None, None, None, None)
    assert about.is_empty


@pytest.mark.parametrize("value", [None, "", "  \n ", 5, ["x"]])
def test_blank_or_non_text_is_none(value: object) -> None:
    assert clean_text(value) is None
    assert clean_company_about({"country": value, "industry": value, "longBusinessSummary": value}).is_empty


def test_whitespace_keeps_newlines_collapses_spaces_and_trims() -> None:
    assert clean_text("\t a   b \r\n  c\rd \n") == "a b\nc\nd"


@pytest.mark.parametrize(
    "website", ["https://a.example/x?y=1", "http://a.example", "HTTPS://A.example", "http://localhost:8000/x"]
)
def test_website_kept_when_http_with_host(website: str) -> None:
    assert clean_company_about({"website": f" {website} "}).website == website


@pytest.mark.parametrize(
    "website",
    [
        "ftp://a.example",
        "www.example.com",
        "https://",
        "http:///path",
        "javascript:alert(1)",
        "https://a b.example",
        7,
        "",
    ],
)
def test_website_dropped_otherwise(website: object) -> None:
    assert clean_company_about({"website": website}).website is None


@pytest.mark.parametrize("employees", [0, -3, 1.5, 100.0, "100", True, None])
def test_employees_dropped_unless_positive_whole_number(employees: object) -> None:
    assert clean_company_about({"fullTimeEmployees": employees}).employees is None


def test_employees_kept() -> None:
    assert clean_company_about({"fullTimeEmployees": 1}).employees == 1


@pytest.mark.parametrize(
    "title", ["Chairman & CEO", "President and CEO", "Co-CEO", "Chief Executive Officer", "chief   executive", "ceo"]
)
def test_chief_executive_titles_that_match(title: str) -> None:
    about = clean_company_about({"companyOfficers": [{"name": "N", "title": title}]})
    assert about.chief_executive == ChiefExecutive("N", " ".join(title.split()))


@pytest.mark.parametrize(
    "title",
    [
        "Vice President, CEO Office",
        "Deputy CEO",
        "Assistant to the CEO",
        "VP, Chief Executive Support",
        "Chief Financial Officer",
        "Director of Ceopolis",
    ],
)
def test_titles_that_are_not_a_chief_executive(title: str) -> None:
    assert clean_company_about({"companyOfficers": [{"name": "N", "title": title}]}).chief_executive is None


def test_first_matching_officer_wins() -> None:
    officers = [
        {"name": "V", "title": "Vice President, CEO Office"},
        {"name": "First", "title": "CEO"},
        {"name": "Second", "title": "Chief Executive Officer"},
    ]
    assert clean_company_about({"companyOfficers": officers}).chief_executive == ChiefExecutive("First", "CEO")


def test_officer_list_without_chief_executive() -> None:
    officers = [{"name": "A", "title": "Chief Financial Officer"}, {"name": "B", "title": None}, {"name": "C"}]
    assert clean_company_about({"companyOfficers": officers}).chief_executive is None


def test_officer_with_blank_name_does_not_match() -> None:
    officers = [{"name": "  ", "title": "CEO"}, {"title": "CEO"}, {"name": "Real", "title": "CEO"}]
    assert clean_company_about({"companyOfficers": officers}).chief_executive == ChiefExecutive("Real", "CEO")
    assert clean_company_about({"companyOfficers": officers[:2]}).chief_executive is None


@pytest.mark.parametrize("officers", [None, "CEO", {"name": "N", "title": "CEO"}, ["CEO", 3]])
def test_malformed_officer_list_gives_none(officers: object) -> None:
    assert clean_company_about({"companyOfficers": officers}).chief_executive is None


def test_any_one_field_makes_it_not_empty() -> None:
    assert not clean_company_about({"industry": "Banks"}).is_empty


def test_payload_round_trip_has_all_six_keys() -> None:
    about = clean_company_about(_FULL)
    payload = company_about_payload(about)
    assert list(payload) == ["description", "website", "country", "employees", "chief_executive", "industry"]
    assert payload["chief_executive"] == {"name": "J. Quincey", "title": "Chairman & CEO"}
    assert company_about_from_payload(payload) == about


def test_payload_of_partial_details_keeps_every_key() -> None:
    payload = company_about_payload(clean_company_about({"industry": "Banks"}))
    assert payload == {
        "description": None,
        "website": None,
        "country": None,
        "employees": None,
        "chief_executive": None,
        "industry": "Banks",
    }
    assert company_about_from_payload(payload).industry == "Banks"


def test_payload_missing_a_key_is_refused() -> None:
    with pytest.raises(ValueError, match="employees"):
        company_about_from_payload({"description": None})
