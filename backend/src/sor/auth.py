"""Who may do what.

The owner has the shared password and can do everything. Everyone else is a
visitor, who can only read projects the owner has published. With no password
set there is nothing to sign in with, so everyone is the owner.
"""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request

from .config import settings

# Everything a visitor may call, always with GET. Anything not listed is refused,
# so a new route stays private until someone adds it here. Note that
# GET .../stages/{n}/run is missing on purpose: it starts a run.
VISITOR_ROUTES = {
    "/api/session",
    "/api/projects",  # the route itself leaves out unpublished projects
    "/api/projects/{project_id}",
    "/api/projects/{project_id}/stages",
    "/api/projects/{project_id}/stages/{stage_number}",
    "/api/projects/{project_id}/report",
    "/api/projects/{project_id}/outputs/{kind}",
    "/api/projects/{project_id}/agents",
}


async def authorize(request: Request, authorization: str = Header(default="")) -> None:
    request.state.is_owner = _is_owner(authorization)
    if request.state.is_owner:
        return
    # A wrong password is an error, not a visit: the sign-in screen relies on it.
    if not authorization and request.method == "GET":
        if request.scope["route"].path in VISITOR_ROUTES and await _is_published(request):
            return
    raise HTTPException(status_code=401, detail="Password required")


def _is_owner(authorization: str) -> bool:
    if not settings.app_password:
        return True
    scheme, _, supplied = authorization.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        supplied.encode(), settings.app_password.encode()
    )


async def _is_published(request: Request) -> bool:
    """True if the request isn't about one project, or that project is published.

    A project that doesn't exist gets the same answer as a private one, so
    visitors can't find out which ids are real.
    """
    project_id = request.path_params.get("project_id")
    if project_id is None:
        return True
    from .main import app_state
    project = await app_state["db"].get_project(project_id)
    return project is not None and project.public
