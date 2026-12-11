"""
Work-order site-material routes.

Provides organization-scoped material requirements,
site deliveries, usage, damage, and returns.
"""

from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    Depends,
    Query,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.deps import (
    OrganizationContext,
    require_permission,
)
from app.database.session import get_db
from app.schemas.work_order_site_material import (
    WorkOrderSiteMaterialCreate,
    WorkOrderSiteMaterialListResponse,
    WorkOrderSiteMaterialMovementCreate,
    WorkOrderSiteMaterialResponse,
    WorkOrderSiteMaterialUpdate,
)
from app.services.work_order_site_material_service import (
    WorkOrderSiteMaterialService,
)


router = APIRouter(
    prefix="/organizations/{organization_id}/work-orders",
    tags=["Work Order Site Materials"],
)


@router.post(
    "/{work_order_id}/site-materials",
    response_model=WorkOrderSiteMaterialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create work-order site material",
)
def create_site_material(
    work_order_id: uuid.UUID,
    payload: WorkOrderSiteMaterialCreate,
    context: OrganizationContext = Depends(
        require_permission("work_orders.update")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.create_material(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        payload=payload,
    )


@router.get(
    "/{work_order_id}/site-materials",
    response_model=WorkOrderSiteMaterialListResponse,
    summary="List work-order site materials",
)
def list_site_materials(
    work_order_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    context: OrganizationContext = Depends(
        require_permission("work_orders.read")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialListResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.list_materials(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        include_inactive=include_inactive,
    )


@router.get(
    "/{work_order_id}/site-materials/{material_id}",
    response_model=WorkOrderSiteMaterialResponse,
    summary="Get work-order site material",
)
def get_site_material(
    work_order_id: uuid.UUID,
    material_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    context: OrganizationContext = Depends(
        require_permission("work_orders.read")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.get_material(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        material_id=material_id,
        include_inactive=include_inactive,
    )


@router.patch(
    "/{work_order_id}/site-materials/{material_id}",
    response_model=WorkOrderSiteMaterialResponse,
    summary="Update work-order site material",
)
def update_site_material(
    work_order_id: uuid.UUID,
    material_id: uuid.UUID,
    payload: WorkOrderSiteMaterialUpdate,
    context: OrganizationContext = Depends(
        require_permission("work_orders.update")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.update_material(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        material_id=material_id,
        payload=payload,
    )


@router.post(
    "/{work_order_id}/site-materials/{material_id}/movements",
    response_model=WorkOrderSiteMaterialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record work-order site material movement",
)
def record_site_material_movement(
    work_order_id: uuid.UUID,
    material_id: uuid.UUID,
    payload: WorkOrderSiteMaterialMovementCreate,
    context: OrganizationContext = Depends(
        require_permission("work_orders.update")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.record_movement(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        material_id=material_id,
        payload=payload,
        actor_user_id=context.membership.user_id,
    )


@router.delete(
    "/{work_order_id}/site-materials/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate work-order site material",
)
def deactivate_site_material(
    work_order_id: uuid.UUID,
    material_id: uuid.UUID,
    context: OrganizationContext = Depends(
        require_permission("work_orders.update")
    ),
    db: Session = Depends(get_db),
) -> Response:
    service = WorkOrderSiteMaterialService(db)

    service.deactivate_material(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        material_id=material_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.patch(
    "/{work_order_id}/site-materials/{material_id}/reactivate",
    response_model=WorkOrderSiteMaterialResponse,
    summary="Reactivate work-order site material",
)
def reactivate_site_material(
    work_order_id: uuid.UUID,
    material_id: uuid.UUID,
    context: OrganizationContext = Depends(
        require_permission("work_orders.update")
    ),
    db: Session = Depends(get_db),
) -> WorkOrderSiteMaterialResponse:
    service = WorkOrderSiteMaterialService(db)

    return service.reactivate_material(
        organization_id=context.organization.id,
        work_order_id=work_order_id,
        material_id=material_id,
    )
