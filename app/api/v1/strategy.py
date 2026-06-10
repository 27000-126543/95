from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.models.models import User, UserRole, StrategyStatus
from app.schemas.schemas import (
    DimmingStrategyCreate, DimmingStrategyUpdate,
    DimmingStrategyResponse, StrategyExecuteRequest
)
from app.utils.security import get_current_user, require_roles
from app.services.strategy_service import (
    create_strategy, get_strategies, get_strategy_by_id,
    update_strategy, approve_strategy, execute_strategy,
    delete_strategy, strategy_to_response, get_strategy_executions
)

router = APIRouter(prefix="/strategies", tags=["调光策略"])


@router.get("", response_model=List[DimmingStrategyResponse])
def list_strategies(
    status: Optional[str] = None,
    area_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    strategies = get_strategies(db, status, area_id, None, skip, limit)
    return [strategy_to_response(db, s) for s in strategies]


@router.post("", response_model=DimmingStrategyResponse)
def create_new_strategy(
    strategy_data: DimmingStrategyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    strategy = create_strategy(db, strategy_data, current_user.id)
    return strategy_to_response(db, strategy)


@router.get("/{strategy_id}", response_model=DimmingStrategyResponse)
def get_strategy_detail(
    strategy_id: int,
    include_executions: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    strategy = get_strategy_by_id(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="策略不存在")
    return strategy_to_response(db, strategy, include_executions)


@router.put("/{strategy_id}", response_model=DimmingStrategyResponse)
def update_existing_strategy(
    strategy_id: int,
    strategy_data: DimmingStrategyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        strategy = update_strategy(db, strategy_id, strategy_data, current_user.id)
        if not strategy:
            raise HTTPException(status_code=404, detail="策略不存在")
        return strategy_to_response(db, strategy)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{strategy_id}/approve", response_model=DimmingStrategyResponse)
def approve_existing_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        strategy = approve_strategy(db, strategy_id, current_user.id, True)
        if not strategy:
            raise HTTPException(status_code=404, detail="策略不存在")
        return strategy_to_response(db, strategy)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{strategy_id}/reject", response_model=DimmingStrategyResponse)
def reject_existing_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        strategy = approve_strategy(db, strategy_id, current_user.id, False)
        if not strategy:
            raise HTTPException(status_code=404, detail="策略不存在")
        return strategy_to_response(db, strategy)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{strategy_id}/execute")
async def execute_existing_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        result = await execute_strategy(db, strategy_id, current_user.id)
        return {
            "success": True,
            "message": "策略执行完成",
            "data": {
                "strategy_id": result["strategy_id"],
                "success_count": result["success_count"],
                "failed_count": result["failed_count"],
                "total_count": result["total_count"]
            }
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{strategy_id}")
def delete_existing_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        success = delete_strategy(db, strategy_id, current_user.id)
        if not success:
            raise HTTPException(status_code=404, detail="策略不存在")
        return {"success": True, "message": "策略已删除"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{strategy_id}/executions")
def list_strategy_executions(
    strategy_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    executions = get_strategy_executions(db, strategy_id=strategy_id, skip=skip, limit=limit)
    result = []
    for exec in executions:
        from app.models.models import Lamp
        lamp = db.query(Lamp).filter(Lamp.id == exec.lamp_id).first()
        result.append({
            "id": exec.id,
            "lamp_id": exec.lamp_id,
            "serial_number": lamp.serial_number if lamp else "",
            "address": lamp.address if lamp else "",
            "original_brightness": exec.original_brightness,
            "new_brightness": exec.new_brightness,
            "executed_at": exec.executed_at,
            "status": exec.status,
            "message": exec.message
        })
    return result
