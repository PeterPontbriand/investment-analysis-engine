"""The Altman Z-Score strategy's vocabulary.

It holds the identifiers, the versions and the strategy's own enumerations.

Like every strategy's vocabulary, this is a leaf: it imports nothing from its package.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

AnalysisId = Literal["altman"]
MethodId = Literal["altman"]

ANALYSIS_ID: Final[AnalysisId] = "altman"
METHOD_ID: Final[MethodId] = "altman"

ConfigSchemaVersion = Literal[1]
CONFIG_SCHEMA_VERSION: Final[ConfigSchemaVersion] = 1

METHOD_VERSION: Final = 2
"""The version of the method's semantics: the two models, their coefficients, their zones and the model selection.

Version 2 adds the preferred share amount to the market value of equity of the classic Z.
"""

OLDER_METHOD_VERSIONS: Final = (1,)
"""Earlier versions of the calculation whose stored results are still read, as they were computed."""

RESULT_SCHEMA_VERSION: Final = 2
"""The version of the stored result's shape."""


class AltmanModel(StrEnum):
    """The model that scored the issuer, chosen from its industry class and never by the user."""

    Z = "z"
    Z_DOUBLE_PRIME = "z_double_prime"


class AltmanZone(StrEnum):
    """The zone a score falls in. The cut-offs belong to the model."""

    SAFE = "safe"
    GREY = "grey"
    DISTRESS = "distress"


HEADLINE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "score": "altman-z-score",
        "zone": "altman-zone",
        "model": "altman-model",
    }
)
"""The glossary term that explains the label of each headline cell, by the cell's key."""

CODE_TERMS: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType(
    {
        "AltmanModel": MappingProxyType(
            {
                AltmanModel.Z.value: "altman-model-z",
                AltmanModel.Z_DOUBLE_PRIME.value: "altman-model-z-double-prime",
            }
        ),
        "AltmanZone": MappingProxyType(
            {
                AltmanZone.SAFE.value: "altman-zone-safe",
                AltmanZone.GREY.value: "altman-zone-grey",
                AltmanZone.DISTRESS.value: "altman-zone-distress",
            }
        ),
    }
)
"""The glossary term that explains each value of each code set this strategy defines, by the name of the OpenAPI
component that carries it."""
