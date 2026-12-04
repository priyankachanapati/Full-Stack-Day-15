"""Runs an approved write through the ticket MCP server, as the person who approved it.

The approval was recorded by the REST API from the signed-in person. The MCP server checks it
again (owner, ticket, exact text, not expired, not used) before it writes.
"""

import json

from sqlalchemy.orm import Session

from ticket_api import models
from ticket_api.agent.runner import AgentSettings, mcp_server


async def execute(
    db: Session, user: models.User, action: models.AgentAction, settings: AgentSettings
) -> tuple[bool, int | None, str]:
    """Returns (written, comment_id, message)."""
    try:
        async with mcp_server(db, user, action.trace_id, settings, "app-approval") as server:
            result = await server.call_tool(
                "add_comment",
                {"ticket_id": action.ticket_id, "body": action.body, "approval_id": action.id},
            )
    except Exception as exc:  # the server could not start or did not answer in time
        return False, None, f"The comment could not be added ({type(exc).__name__})."
    text = result.content[0].text if result.content else "{}"
    if result.is_error:
        try:
            detail = json.loads(text[text.find("{") :]).get("error", "refused")
        except ValueError:
            detail = "refused"
        return False, None, f"The comment was not added: {detail}"
    data = json.loads(text)
    return True, data.get("comment_id"), "The comment was added to the ticket."
