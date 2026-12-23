"""Approval system for tools that require user confirmation.

Flow:
1. Runner yields an 'approval_request' event and waits on an asyncio.Event
2. Frontend shows a Confirmation UI and POSTs the decision
3. The event is set, the runner resumes with the approved/denied result
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

# How long to wait for a user decision before auto-denying (seconds)
APPROVAL_TIMEOUT = 120.0


@dataclass
class PendingApproval:
    """A tool call waiting for user approval."""

    id: str
    tool_name: str
    args: dict[str, Any]
    tool_call_id: str
    event: asyncio.Event = field(default_factory=asyncio.Event)
    approved: bool | None = None
    created_at: float = field(default_factory=time.time)
    # Fingerprint of the target file at preview time (file tools), used to
    # detect a change between the preview and the approved write.
    fingerprint: str | None = None


# Registry of pending approvals: approval_id -> PendingApproval
_pending: dict[str, PendingApproval] = {}


def create_approval(
    tool_name: str,
    args: dict[str, Any],
    tool_call_id: str,
) -> PendingApproval:
    """Create a new pending approval request."""
    approval = PendingApproval(
        id=uuid.uuid4().hex[:12],
        tool_name=tool_name,
        args=args,
        tool_call_id=tool_call_id,
    )
    _pending[approval.id] = approval
    return approval


def resolve_approval(approval_id: str, approved: bool) -> bool:
    """Resolve a pending approval with the user's decision.

    Returns True if the approval was found and resolved, False otherwise.
    """
    approval = _pending.get(approval_id)
    if not approval:
        return False
    approval.approved = approved
    approval.event.set()
    return True


def get_approval(approval_id: str) -> PendingApproval | None:
    """Get a pending approval by ID."""
    return _pending.get(approval_id)


async def wait_for_approval(approval: PendingApproval) -> bool:
    """Wait for the user's decision. Returns True if approved, False if denied/timeout."""
    try:
        await asyncio.wait_for(approval.event.wait(), timeout=APPROVAL_TIMEOUT)
    except asyncio.TimeoutError:
        approval.approved = False
    finally:
        _pending.pop(approval.id, None)
    return approval.approved is True


def list_pending() -> list[dict]:
    """List all pending approvals (for debugging/UI)."""
    return [
        {
            "id": a.id,
            "tool_name": a.tool_name,
            "args": a.args,
            "created_at": a.created_at,
        }
        for a in _pending.values()
    ]
