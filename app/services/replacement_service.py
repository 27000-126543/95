from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional, List
from app.models.models import (
    Lamp, ReplacementTask, Inventory, LampModel,
    MaintenanceTeam, User, Notification, UserRole, LampStatus
)
from app.config import settings
from app.websocket.manager import manager


async def create_replacement_task(
    db: Session,
    lamp_id: int,
    lamp_model_id: int,
    reason: str
) -> ReplacementTask:
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {lamp_id} 不存在")

    inventory = db.query(Inventory).filter(
        Inventory.lamp_model_id == lamp_model_id,
        Inventory.quantity > 0
    ).first()

    task = ReplacementTask(
        lamp_id=lamp_id,
        lamp_model_id=lamp_model_id,
        inventory_id=inventory.id if inventory else None,
        reason=reason,
        status="pending",
        created_at=datetime.utcnow()
    )
    db.add(task)
    db.flush()

    if lamp.area_id:
        team = db.query(MaintenanceTeam).filter(
            MaintenanceTeam.area_id == lamp.area_id
        ).first()
        if team:
            task.team_id = team.id
            
            team_members = db.query(User).filter(
                User.team_id == team.id,
                User.role == UserRole.MAINTENANCE,
                User.is_active == True
            ).all()

            for member in team_members:
                notification = Notification(
                    user_id=member.id,
                    type="replacement_task",
                    title=f"灯具更换任务: {lamp.serial_number}",
                    message=f"路灯 {lamp.serial_number} 需要更换灯具。原因: {reason}",
                    data={"task_id": task.id, "lamp_id": lamp_id}
                )
                db.add(notification)

                await manager.send_to_user({
                    "type": "replacement_alert",
                    "data": {
                        "task_id": task.id,
                        "lamp_id": lamp_id,
                        "serial_number": lamp.serial_number,
                        "lamp_model_id": lamp_model_id,
                        "reason": reason,
                        "inventory_available": inventory.quantity if inventory else 0
                    }
                }, member.id)

    db.commit()
    db.refresh(task)

    return task


async def update_replacement_task(
    db: Session,
    task_id: int,
    status: str,
    operator_id: int,
    scheduled_date: Optional[datetime] = None,
    assignee_id: Optional[int] = None
) -> ReplacementTask:
    task = db.query(ReplacementTask).filter(ReplacementTask.id == task_id).first()
    if not task:
        raise ValueError(f"更换任务ID {task_id} 不存在")

    task.status = status
    if scheduled_date:
        task.scheduled_date = scheduled_date
    if assignee_id:
        task.assignee_id = assignee_id

    if status == "completed":
        task.completed_date = datetime.utcnow()
        
        if task.inventory_id:
            inventory = db.query(Inventory).filter(Inventory.id == task.inventory_id).first()
            if inventory and inventory.quantity > 0:
                inventory.quantity -= 1

        lamp = db.query(Lamp).filter(Lamp.id == task.lamp_id).first()
        if lamp:
            lamp.status = LampStatus.NORMAL
            lamp.total_operating_hours = 0
            lamp.last_maintenance = datetime.utcnow()

    db.commit()
    db.refresh(task)

    return task


def get_replacement_tasks(
    db: Session,
    status: Optional[str] = None,
    team_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
) -> List[ReplacementTask]:
    query = db.query(ReplacementTask)
    
    if status:
        query = query.filter(ReplacementTask.status == status)
    if team_id:
        query = query.filter(ReplacementTask.team_id == team_id)
    
    return query.order_by(ReplacementTask.created_at.desc()).offset(skip).limit(limit).all()


async def check_low_inventory(db: Session) -> List[Inventory]:
    low_inventory = db.query(Inventory).filter(
        Inventory.quantity <= Inventory.minimum_stock
    ).all()

    for item in low_inventory:
        lamp_model = db.query(LampModel).filter(LampModel.id == item.lamp_model_id).first()
        
        supervisors = db.query(User).filter(
            User.role == UserRole.SUPERVISOR,
            User.is_active == True
        ).all()

        for supervisor in supervisors:
            existing_notification = db.query(Notification).filter(
                Notification.user_id == supervisor.id,
                Notification.type == "low_inventory",
                Notification.data["lamp_model_id"].as_integer() == item.lamp_model_id,
                Notification.is_read == False
            ).first()

            if not existing_notification:
                notification = Notification(
                    user_id=supervisor.id,
                    type="low_inventory",
                    title=f"库存不足告警: {lamp_model.name if lamp_model else '未知型号'}",
                    message=f"灯具型号库存不足，当前库存: {item.quantity}，最低库存: {item.minimum_stock}",
                    data={"inventory_id": item.id, "lamp_model_id": item.lamp_model_id}
                )
                db.add(notification)

    db.commit()
    return low_inventory
