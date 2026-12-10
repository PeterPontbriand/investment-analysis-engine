"""The SEC identity the engine sends to say who is asking: the name and email of the user who owns the database.

The user's name and email live in the service store, in the settings folder, and are read at each operation, so a
change made by any interface applies to the next request without a restart. The command line puts the
``SEC_USER_AGENT`` environment variable, or the same entry of the settings folder's ``.env`` file, before them, for
developers' scripts and tests. A server never reads that variable. No message or log line contains the value.
"""

from typing import Final

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.service_store import read_store
from investment_analysis_engine.application.users import owner_identity

ENVIRONMENT_NAME: Final = "SEC_USER_AGENT"
"""The environment variable and settings-file key that name the identity on the command line, in any letter case."""


def _environment_identity(context: ApplicationContext) -> str | None:
    """Return the command line's identity from the environment or the settings file, trimmed, or ``None``."""
    if not context.environment_sec_identity:
        return None
    value = context.settings.sec_user_agent
    return value.strip() if value is not None and value.strip() else None


def user_sec_identity(context: ApplicationContext) -> str | None:
    """Return the name and email of the user who owns the database, or ``None`` unless both are set.

    Raises:
        ServiceStoreUnreadableError: If the service store exists but cannot be read.
    """
    store = read_store(context.settings.config_dir)
    return None if store is None else owner_identity(store)


def effective_sec_identity(context: ApplicationContext) -> str | None:
    """Return the identity to send with a request to SEC, or ``None`` when there is none.

    Raises:
        ServiceStoreUnreadableError: If the service store exists but cannot be read.
    """
    return _environment_identity(context) or user_sec_identity(context)


def sec_identity_configured(context: ApplicationContext) -> bool:
    """Return whether the engine has an identity to send with its requests to SEC.

    Raises:
        ServiceStoreUnreadableError: If the service store exists but cannot be read.
    """
    return effective_sec_identity(context) is not None


__all__ = ["ENVIRONMENT_NAME", "effective_sec_identity", "sec_identity_configured", "user_sec_identity"]
