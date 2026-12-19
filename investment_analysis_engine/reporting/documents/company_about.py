"""The company details document: the current description, website, country, employees, chief executive and industry.

One document serves both the read of the stored details and the lookup, and the command line writes it with
``--json``. It always describes stored details; a ticker with none is a failure, not a document. The details describe
the company as it is when they were checked and are not part of any analysis.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.data.company_about import ChiefExecutive
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.repositories.company_about import CompanyAboutRecord
from investment_analysis_engine.reporting.documents.license_marks import (
    LicenseClassesPart,
    classes_of_providers,
    whole_document_marks,
)
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp


class ChiefExecutivePart(BaseModel):
    """A company's chief executive: the name and the title, both as the data source writes them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = outside_text("The chief executive's name, as the data source writes it.")
    title: str | None = outside_text("The chief executive's title, as the data source writes it; null when none.")


class CompanyAboutDocument(BaseModel):
    """The current details of one company, with when they were checked and which data source gave them.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    ticker: str = Field(description="The ticker the details describe, trimmed and upper-cased.")
    refreshed_at: DocumentTimestamp = Field(
        description=(
            "When the details were last checked with the data source, as an ISO 8601 instant with its offset. "
            "Details that are older than the configured freshness window are still served."
        )
    )
    provider_id: str = Field(
        description="The data source that gave the details; /v1/info lists the data sources with their names."
    )
    description: str | None = outside_text(
        "What the company does, in the data source's words, with line breaks kept; null when none."
    )
    website: str | None = outside_text("The company's web address, an http or https address; null when none.")
    country: str | None = outside_text("The country the company is based in, as the data source writes it.")
    employees: int | None = Field(description="The number of full-time employees; null when none is given.")
    chief_executive: ChiefExecutivePart | None = Field(
        description="The company's chief executive; null when the data source names none."
    )
    industry: str | None = outside_text(
        "The industry the data source places the company in, as it writes it; no classification scheme is applied, "
        "and null when none is given."
    )
    license_classes: LicenseClassesPart = Field(
        description="The license class of the data source that gave the details. The document is marked as a whole."
    )


def _chief_executive_part(chief: ChiefExecutive | None) -> ChiefExecutivePart | None:
    """Return the document part of the chief executive, or ``None``."""
    return None if chief is None else ChiefExecutivePart(name=chief.name, title=chief.title)


def _chief_executive_text(chief: ChiefExecutivePart | None) -> str | None:
    """Return the chief executive's name and title as one line, or ``None``."""
    if chief is None:
        return None
    return chief.name if chief.title is None else f"{chief.name}, {chief.title}"


def build_company_about_document(stored: CompanyAboutRecord) -> CompanyAboutDocument:
    """Build the document of stored or freshly looked-up company details."""
    about = stored.about
    return CompanyAboutDocument(
        ticker=stored.ticker,
        refreshed_at=stored.refreshed_at,
        provider_id=stored.provider_id,
        description=about.description,
        website=about.website,
        country=about.country,
        employees=about.employees,
        chief_executive=_chief_executive_part(about.chief_executive),
        industry=about.industry,
        license_classes=whole_document_marks(classes_of_providers((stored.provider_id,))),
    )


def render_company_about_text(document: CompanyAboutDocument) -> str:
    """Render the document as the lines the command line prints.

    A detail the data source did not give has no line. The last lines say when and from where the details were
    checked, and that they are not part of any analysis.
    """
    lines = [document.ticker]
    if document.description is not None:
        lines.append(document.description)
    chief_text = _chief_executive_text(document.chief_executive)
    details = (
        ("Website", document.website),
        ("Country", document.country),
        ("Employees", None if document.employees is None else f"{document.employees:,}"),
        ("Chief executive", chief_text),
        ("Industry", document.industry),
    )
    lines.extend(f"{label}: {value}" for label, value in details if value is not None)
    lines.append(f"Checked {document.refreshed_at.isoformat()} from {provider_display_name(document.provider_id)}.")
    lines.append("Current details, not part of any analysis.")
    return "\n".join(lines)


__all__ = [
    "ChiefExecutivePart",
    "CompanyAboutDocument",
    "build_company_about_document",
    "render_company_about_text",
]
