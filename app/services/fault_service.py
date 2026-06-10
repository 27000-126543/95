from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional, List
from app.models.models import (
    Lamp, WorkOrder, FaultType, WorkOrderStatus,
    MaintenanceTeam, User, UserRole, Area, Notification,
    LampStatus
)
from app.schemas.schemas import WorkOrderCreate, WorkOrderUpdate
from app.utils.helpers import generate_order_no, haversine_distance
from app.config import settings
from app.websocket.manager import manager


FAULT_TYPE_MAPPING = {
    "over_current": FaultType.OVER_CURRENT,
    "over_voltage": FaultType.OVER_VOLTAGE,
    "under_voltage": FaultType.UNDER_VOLTAGE,
    "no_power": FaultType.NO_POWER,
    "short_circuit": FaultType.SHORT_CIRCUIT,
    "sensor_error": FaultType.SENSOR_ERROR,
    "communication_error": FaultType.COMMUNICATION_ERROR
}

FAULT_DESCRIPTIONS = {
    FaultType.OVER_CURRENT: "电流超出额定值15%以上",
    FaultType.OVER_VOLTAGE: "电压超出额定值15%以上",
    FaultType.UNDER_VOLTAGE: "电压低于额定值15%以下",
    FaultType.NO_POWER: "无电流，可能断电或短路",
    FaultType.SHORT_CIRCUIT: "检测到短路异常",
    FaultType.SENSOR_ERROR: "传感器数据异常",
    FaultType.COMMUNICATION_ERROR: "通信模块故障"
}


async def check_and_create_fault_order(db: Session, lamp_id: int, anomaly_type: str) -> Optional[WorkOrder]:
    existing_order = db.query(WorkOrder).filter(
        WorkOrder.lamp_id == lamp_id,
        WorkOrder.status.in_([
            WorkOrderStatus.PENDING,
            WorkOrderStatus.ASSIGNED,
            WorkOrderStatus.ACCEPTED,
            WorkOrderStatus.IN_PROGRESS
        ]),
        WorkOrder.fault_type == FAULT_TYPE_MAPPING.get(anomaly_type)
    ).first()

    if existing_order:
        return None

    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        return None

    fault_type = FAULT_TYPE_MAPPING.get(anomaly_type)
    if not fault_type:
        return None

    severity = 3
    if fault_type in [FaultType.SHORT_CIRCUIT, FaultType.NO_POWER]:
        severity = 5
    elif fault_type in [FaultType.OVER_CURRENT, FaultType.OVER_VOLTAGE]:
        severity = 4

    order = await create_work_order(db, WorkOrderCreate(
        lamp_id=lamp_id,
        fault_type=fault_type,
        fault_description=FAULT_DESCRIPTIONS.get(fault_type, "未知故障"),
        severity=severity
    ))

    lamp.status = LampStatus.FAULTY
    db.commit()

    return order


async def create_work_order(db: Session, order_data: WorkOrderCreate) -> WorkOrder:
    lamp = db.query(Lamp).filter(Lamp.id == order_data.lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {order_data.lamp_id} 不存在")

    order_no = generate_order_no()
    
    order = WorkOrder(
        order_no=order_no,
        lamp_id=order_data.lamp_id,
        fault_type=order_data.fault_type,
        fault_description=order_data.fault_description,
        status=WorkOrderStatus.PENDING,
        severity=order_data.severity,
        created_at=datetime.utcnow()
    )
    db.add(order)
    db.flush()

    await assign_work_order_to_nearest_team(db, order, lamp)

    db.commit()
    db.refresh(order)

    await manager.broadcast_fault_alert({
        "order_id": order.id,
        "order_no": order.order_no,
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "address": lamp.address,
        "fault_type": order.fault_type.value,
        "fault_description": order.fault_description,
        "severity": order.severity,
        "team_id": order.team_id,
        "timestamp": datetime.utcnow().isoformat()
    })

    return order


async def assign_work_order_to_nearest_team(db: Session, order: WorkOrder, lamp: Lamp):
    teams_in_area = db.query(MaintenanceTeam).filter(
        MaintenanceTeam.area_id == lamp.area_id
    ).all()

    if not teams_in_area:
        all_teams = db.query(MaintenanceTeam).all()
        teams_in_area = all_teams

    nearest_team = None
    min_distance = float('inf')

    for team in teams_in_area:
        area = db.query(Area).filter(Area.id == team.area_id).first()
        team_lamps = db.query(Lamp).filter(Lamp.area_id == team.area_id).all()
        
        if team_lamps:
            avg_lat = sum(l.latitude for l in team_lamps) / len(team_lamps)
            avg_lon = sum(l.longitude for l in team_lamps) / len(team_lamps)
        else:
            continue

        distance = haversine_distance(
            lamp.latitude, lamp.longitude,
            avg_lat, avg_lon
        )

        if distance < min_distance:
            min_distance = distance
            nearest_team = team

    if nearest_team:
        order.team_id = nearest_team.id
        order.status = WorkOrderStatus.ASSIGNED
        order.assigned_at = datetime.utcnow()

        team_members = db.query(User).filter(
            User.team_id == nearest_team.id,
            User.role == UserRole.MAINTENANCE,
            User.is_active == True
        ).all()

        for member in team_members:
            notification = Notification(
                user_id=member.id,
                type="fault_alert",
                title=f"新故障工单: {order.order_no}",
                message=f"路灯 {lamp.serial_number} 发生{order.fault_type.value}故障，请及时处理。位置: {lamp.address}",
                data={"order_id": order.id, "lamp_id": lamp.id}
            )
            db.add(notification)
            
            await manager.send_to_user({
                "type": "notification",
                "data": {
                    "title": notification.title,
                    "message": notification.message,
                    "order_id": order.id
                }
            }, member.id)


async def accept_work_order(db: Session, order_id: int, user_id: int) -> WorkOrder:
    order = db.query(WorkOrder).filter(WorkOrder.id == order_id).first()
    if not order:
        raise ValueError(f"工单ID {order_id} 不存在")

    if order.status not in [WorkOrderStatus.PENDING, WorkOrderStatus.ASSIGNED]:
        raise ValueError(f"工单状态不允许接单")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError(f"用户ID {user_id} 不存在")

    order.status = WorkOrderStatus.ACCEPTED
    order.assignee_id = user_id
    order.accepted_at = datetime.utcnow()

    db.commit()
    db.refresh(order)

    await manager.broadcast_work_order_update({
        "order_id": order.id,
        "order_no": order.order_no,
        "status": order.status.value,
        "assignee_id": user_id,
        "assignee_name": user.full_name,
        "timestamp": datetime.utcnow().isoformat()
    })

    return order


async def update_work_order_status(
    db: Session,
    order_id: int,
    status_update: WorkOrderUpdate,
    operator_id: int
) -> WorkOrder:
    order = db.query(WorkOrder).filter(WorkOrder.id == order_id).first()
    if not order:
        raise ValueError(f"工单ID {order_id} 不存在")

    if status_update.status:
        order.status = status_update.status
        if status_update.status == WorkOrderStatus.COMPLETED:
            order.completed_at = datetime.utcnow()
            
            lamp = db.query(Lamp).filter(Lamp.id == order.lamp_id).first()
            if lamp and lamp.status == LampStatus.FAULTY:
                lamp.status = LampStatus.NORMAL

    if status_update.assignee_id:
        order.assignee_id = status_update.assignee_id

    if status_update.resolution:
        order.resolution = status_update.resolution

    db.commit()
    db.refresh(order)

    await manager.broadcast_work_order_update({
        "order_id": order.id,
        "order_no": order.order_no,
        "status": order.status.value,
        "assignee_id": order.assignee_id,
        "resolution": order.resolution,
        "timestamp": datetime.utcnow().isoformat()
    })

    return order


async def check_and_escalate_overdue_orders(db: Session) -> List[WorkOrder]:
    escalated_orders = []
    
    threshold_time = datetime.utcnow() - timedelta(minutes=settings.FAULT_TIMEOUT_MINUTES)
    
    overdue_orders = db.query(WorkOrder).filter(
        WorkOrder.status == WorkOrderStatus.ASSIGNED,
        WorkOrder.accepted_at.is_(None),
        WorkOrder.assigned_at <= threshold_time,
        WorkOrder.is_escalated == False
    ).all()

    for order in overdue_orders:
        order.is_escalated = True
        order.escalated_at = datetime.utcnow()
        order.status = WorkOrderStatus.ESCALATED

        team = db.query(MaintenanceTeam).filter(MaintenanceTeam.id == order.team_id).first()
        if team and team.supervisor_id:
            order.escalated_to = team.supervisor_id
            
            supervisor = db.query(User).filter(User.id == team.supervisor_id).first()
            if supervisor:
                notification = Notification(
                    user_id=supervisor.id,
                    type="escalation",
                    title=f"工单超时升级通知: {order.order_no}",
                    message=f"工单 {order.order_no} 已超过 {settings.FAULT_TIMEOUT_MINUTES} 分钟未接单，请立即处理。",
                    data={"order_id": order.id, "escalated": True}
                )
                db.add(notification)

                await manager.send_to_user({
                    "type": "escalation_alert",
                    "data": {
                        "order_id": order.id,
                        "order_no": order.order_no,
                        "fault_type": order.fault_type.value,
                        "assigned_at": order.assigned_at.isoformat(),
                        "timeout_minutes": settings.FAULT_TIMEOUT_MINUTES
                    }
                }, supervisor.id)

        escalated_orders.append(order)
        await manager.broadcast_work_order_update({
            "order_id": order.id,
            "order_no": order.order_no,
            "status": "escalated",
            "is_escalated": True,
            "escalated_at": datetime.utcnow().isoformat(),
            "escalated_to": order.escalated_to
        })

    db.commit()
    return escalated_orders


def get_work_orders(
    db: Session,
    status: Optional[WorkOrderStatus] = None,
    team_id: Optional[int] = None,
    assignee_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
) -> List[WorkOrder]:
    query = db.query(WorkOrder)
    
    if status:
        query = query.filter(WorkOrder.status == status)
    if team_id:
        query = query.filter(WorkOrder.team_id == team_id)
    if assignee_id:
        query = query.filter(WorkOrder.assignee_id == assignee_id)
    
    return query.order_by(WorkOrder.created_at.desc()).offset(skip).limit(limit).all()
