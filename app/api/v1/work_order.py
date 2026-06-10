from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app.models.models import User, UserRole, WorkOrderStatus, WorkOrder
from app.schemas.schemas import (
    WorkOrderCreate, WorkOrderUpdate, WorkOrderResponse
)
from app.utils.security import get_current_user, require_roles
from app.services.fault_service import (
    create_work_order, accept_work_order, update_work_order_status,
    get_work_orders
)

router = APIRouter(prefix="/work-orders", tags=["故障工单"])


@router.get("", response_model=List[WorkOrderResponse])
def list_work_orders(
    status: Optional[WorkOrderStatus] = None,
    team_id: Optional[int] = None,
    assignee_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    if current_user.role == UserRole.MAINTENANCE and current_user.team_id:
        team_id = team_id or current_user.team_id
        assignee_id = assignee_id or current_user.id
    
    return get_work_orders(db, status, team_id, assignee_id, skip, limit)


@router.get("/{order_id}", response_model=WorkOrderResponse)
def get_work_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    order = db.query(WorkOrder).filter(WorkOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="工单不存在")
    return order


@router.post("", response_model=WorkOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: WorkOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    try:
        return await create_work_order(db, order_data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{order_id}/accept", response_model=WorkOrderResponse)
async def accept_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MAINTENANCE, UserRole.ADMIN))
):
    try:
        return await accept_work_order(db, order_id, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{order_id}", response_model=WorkOrderResponse)
async def update_order(
    order_id: int,
    order_data: WorkOrderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    try:
        return await update_work_order_status(db, order_id, order_data, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
