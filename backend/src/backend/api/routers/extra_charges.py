from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_extra_charge,
    get_current_user,
    get_list_extra_charges,
    get_request_context,
    get_update_extra_charge,
)
from backend.api.schemas.extra_charges import (
    CreateExtraChargeRequest,
    ExtraChargeResponse,
    UpdateExtraChargeRequest,
)
from backend.application.extra_charges import (
    CreateExtraCharge,
    CreateExtraChargeCommand,
    ListExtraCharges,
    UpdateExtraCharge,
    UpdateExtraChargeCommand,
)
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.users import User

# Reading is open to the roles that apply charges (`extra_charges`: the manager and the
# receptionist); writing is the manager's (`configuration`).
router = APIRouter(prefix="/cargos-extra", tags=["extra-charges"])


@router.get(
    "",
    response_model=list[ExtraChargeResponse],
    dependencies=[Depends(require_module(Module.EXTRA_CHARGES))],
)
async def list_extra_charges(
    list_extra_charges_use_case: Annotated[ListExtraCharges, Depends(get_list_extra_charges)],
    user: Annotated[User, Depends(get_current_user)],
    include_inactive: bool = False,
) -> list[ExtraChargeResponse]:
    """Active charges; `include_inactive` (manager only) adds the closed ones for the config screen."""
    if include_inactive and not ROLE_ACCESS[user.role].allows(Module.CONFIGURATION):
        raise ModuleAccessDeniedError
    charges = await list_extra_charges_use_case.execute(include_inactive=include_inactive)
    return [ExtraChargeResponse.from_extra_charge(charge) for charge in charges]


@router.post(
    "",
    response_model=ExtraChargeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def create_extra_charge(
    body: CreateExtraChargeRequest,
    create_extra_charge_use_case: Annotated[CreateExtraCharge, Depends(get_create_extra_charge)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ExtraChargeResponse:
    charge = await create_extra_charge_use_case.execute(
        CreateExtraChargeCommand(
            name=body.name,
            suggested_amount=body.suggested_amount,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return ExtraChargeResponse.from_extra_charge(charge)


@router.patch(
    "/{extra_charge_id}",
    response_model=ExtraChargeResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_extra_charge(
    extra_charge_id: int,
    body: UpdateExtraChargeRequest,
    update_extra_charge_use_case: Annotated[UpdateExtraCharge, Depends(get_update_extra_charge)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ExtraChargeResponse:
    """A system charge can be renamed and repriced, but not deactivated (409)."""
    command = UpdateExtraChargeCommand(
        extra_charge_id=extra_charge_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return ExtraChargeResponse.from_extra_charge(
        await update_extra_charge_use_case.execute(command)
    )
