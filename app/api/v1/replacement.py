from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.models.models import User, UserRole, ReplacementTask
from app.schemas.schemas import ReplacementTaskResponse
from app.utils.security import get_current_user, require_roles
from app.services.replacement_service import (
    create_replacement_task, update_replacement_task,
    get_replacement_tasks, check_low_inventory
)

router = APIRouter(prefix="/replacement", tags=["灯具更换"])


@router.get("/tasks", response_model=List[ReplacementTaskResponse])
def list_replacement_tasks(
    status: Optional[str] = None,
    team_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR))
):
    if current_user.role == UserRole.MAINTENANCE and current_user.team_id:
        team_id = team_id or current_user.team_id
    
    return get_replacement_tasks(db, status, team_id, skip, limit)


@router.get("/tasks/{task_id}", response_model=ReplacementTaskResponse)
def get_replacement_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR))
):
    task = db.query(ReplacementTask).filter(ReplacementTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="更换任务不存在")
    return task


@router.post("/tasks/{task_id}", response_model=ReplacementTaskResponse)
async def update_task(
    task_id: int,
    status: str,
    scheduled_date: Optional[datetime] = None,
    assignee_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    try:
        return await update_replacement_task(
            db, task_id, status, current_user.id, scheduled_date, assignee_id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/check-inventory")
async def check_inventory(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR))
):
    low_inventory = await check_low_inventory(db)
    return {
        "message": f"检查完成，发现 {len(low_inventory)} 个低库存项",
        "low_inventory_count": len(low_inventory)
    }
