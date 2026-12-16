from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_get_policies,
    get_request_context,
    get_update_policies,
)
from backend.api.schemas.policies import PoliciesResponse, UpdatePoliciesRequest
from backend.application.policies import GetPolicies, UpdatePolicies, UpdatePoliciesCommand
from backend.domain.access import Module

# Reading is open to the roles that need them (`policies`: the manager and the receptionist, who
# quotes deposits and hold times); writing is the manager's (`configuration`).
router = APIRouter(prefix="/politicas", tags=["policies"])


@router.get(
    "",
    response_model=PoliciesResponse,
    dependencies=[Depends(require_module(Module.POLICIES))],
)
async def get_policies(
    get_policies_use_case: Annotated[GetPolicies, Depends(get_get_policies)],
) -> PoliciesResponse:
    return PoliciesResponse.from_policies(await get_policies_use_case.execute())


@router.put(
    "",
    response_model=PoliciesResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_policies(
    body: UpdatePoliciesRequest,
    update_policies_use_case: Annotated[UpdatePolicies, Depends(get_update_policies)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> PoliciesResponse:
    """Replaces the policies. They apply to the reservations created from now on."""
    updated = await update_policies_use_case.execute(
        UpdatePoliciesCommand(
            values=body.to_values(), actor=context.actor, ip_address=context.ip_address
        )
    )
    return PoliciesResponse.from_policies(updated)
