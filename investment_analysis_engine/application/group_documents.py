"""The group documents' builders: what a person or an application is shown of the group."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from investment_analysis_engine.application.group import (
    DEFAULT_LISTEN_PORT,
    GroupMember,
    GroupState,
    OpenPairing,
)
from investment_analysis_engine.workspace_documents.group import (
    GroupDocument,
    GroupHostDocument,
    GroupListeningDocument,
    GroupMemberDocument,
    PairingRequestDocument,
)


@dataclass(frozen=True)
class LanStatus:
    """What the running service knows about its listening on the local network.

    Attributes:
        state: ``listening`` when the service listens on the address the group names, ``unavailable`` when it could
            not.
        detail: Why it could not, in words for a person; ``None`` when it listens.
    """

    state: Literal["listening", "unavailable"]
    detail: str | None = None


def build_member_document(member: GroupMember) -> GroupMemberDocument:
    """Return the document of one member; it holds no credential and no hash."""
    return GroupMemberDocument(member_id=member.member_id, name=member.name, joined_at=member.joined_at)


def _request_document(pairing: OpenPairing) -> PairingRequestDocument | None:
    """Return the computer waiting to be confirmed, or ``None`` when none has shown its number."""
    request = pairing.request
    if request is None or request.number is None or request.name is None or request.accepted:
        return None
    return PairingRequestDocument(request_id=request.request_id, name=request.name, number=request.number)


def build_group_document(
    state: GroupState | None, *, fingerprint: str | None, lan: LanStatus | None, now: datetime
) -> GroupDocument:
    """Return what this Engine keeps of its group.

    Args:
        state: The group, or ``None`` when the Engine has none.
        fingerprint: The fingerprint of the group's certificate.
        lan: What the running service reports of its listening, or ``None`` when the caller cannot see the service.
        now: The instant a pairing code is judged against.
    """
    address = None if state is None else state.listen_address
    port = DEFAULT_LISTEN_PORT if state is None else state.listen_port
    if address is None:
        listening = GroupListeningDocument(state="off", address=None, port=port, detail=None)
    elif lan is None:
        listening = GroupListeningDocument(state="configured", address=address, port=port, detail=None)
    else:
        listening = GroupListeningDocument(state=lan.state, address=address, port=port, detail=lan.detail)
    if state is None:
        return GroupDocument(
            in_group=False,
            group_id=None,
            membership=None,
            engine_name=None,
            certificate_fingerprint=None,
            members=(),
            host=None,
            pairing_open=False,
            pairing_expires_at=None,
            listening=listening,
        )
    pairing = state.pairing
    open_now = pairing is not None and pairing.expires_at > now
    return GroupDocument(
        in_group=True,
        group_id=state.group_id,
        membership=state.membership,
        engine_name=state.engine_name,
        certificate_fingerprint=fingerprint,
        members=tuple(build_member_document(member) for member in state.members),
        host=None
        if state.host is None
        else GroupHostDocument(
            name=state.host.name, address=state.host.address, port=state.host.port, member_id=state.host.member_id
        ),
        pairing_open=open_now,
        pairing_expires_at=pairing.expires_at if pairing is not None and open_now else None,
        pairing_request=_request_document(pairing) if pairing is not None and open_now else None,
        listening=listening,
    )


__all__ = ["LanStatus", "build_group_document", "build_member_document"]
