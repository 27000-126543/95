from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional
from app.models.models import Lamp, PowerSource, Notification, User, UserRole
from app.config import settings
from app.websocket.manager import manager


async def check_solar_battery_and_switch(db: Session, lamp_id: int) -> Optional[dict]:
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        return None

    if lamp.power_source == PowerSource.MAINS:
        if lamp.solar_battery_level >= 50:
            return await switch_power_source(db, lamp, PowerSource.HYBRID, "太阳能电量恢复，切换至混合供电")
        return None

    if lamp.solar_battery_level < settings.SOLAR_LOW_THRESHOLD:
        result = await switch_power_source(db, lamp, PowerSource.MAINS, f"太阳能电量低于{settings.SOLAR_LOW_THRESHOLD}%，切换至市电")
        if result:
            await create_charging_notification(db, lamp)
        return result

    return None


async def switch_power_source(
    db: Session,
    lamp: Lamp,
    new_source: PowerSource,
    reason: str
) -> dict:
    previous_source = lamp.power_source
    lamp.power_source = new_source

    from app.models.models import Area, MaintenanceTeam
    
    area = db.query(Area).filter(Area.id == lamp.area_id).first()
    team = db.query(MaintenanceTeam).filter(MaintenanceTeam.area_id == lamp.area_id).first()
    area_name = area.name if area else "未知区域"
    team_name = team.name if team else "未分配维修队"

    recipients = db.query(User).filter(
        User.role.in_([UserRole.SUPERVISOR, UserRole.MAINTENANCE, UserRole.MUNICIPAL, UserRole.ADMIN]),
        User.is_active == True
    ).all()

    for recipient in recipients:
        notification = Notification(
            user_id=recipient.id,
            type="power_source_switch",
            title=f"电源切换通知: {lamp.serial_number}",
            message=f"路灯 {lamp.serial_number}（{area_name}）已从 {previous_source.value} 切换至 {new_source.value}。原因: {reason}",
            data={
                "lamp_id": lamp.id,
                "serial_number": lamp.serial_number,
                "previous_source": previous_source.value,
                "new_source": new_source.value,
                "solar_battery_level": lamp.solar_battery_level,
                "area_id": lamp.area_id,
                "area_name": area_name,
                "team_name": team_name,
                "address": lamp.address,
                "reason": reason
            }
        )
        db.add(notification)

    db.commit()

    await manager.broadcast_power_source_switch({
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "previous_source": previous_source.value,
        "new_source": new_source.value,
        "reason": reason,
        "solar_battery_level": lamp.solar_battery_level,
        "area_id": lamp.area_id,
        "area_name": area_name,
        "team_name": team_name,
        "address": lamp.address,
        "latitude": lamp.latitude,
        "longitude": lamp.longitude,
        "timestamp": datetime.utcnow().isoformat()
    })

    return {
        "lamp_id": lamp.id,
        "previous_source": previous_source,
        "new_source": new_source,
        "reason": reason,
        "timestamp": datetime.utcnow()
    }


async def create_charging_notification(db: Session, lamp: Lamp):
    from app.models.models import Area, MaintenanceTeam
    
    area = db.query(Area).filter(Area.id == lamp.area_id).first()
    team = db.query(MaintenanceTeam).filter(MaintenanceTeam.area_id == lamp.area_id).first()
    
    recipients = db.query(User).filter(
        User.role.in_([UserRole.SUPERVISOR, UserRole.MAINTENANCE, UserRole.MUNICIPAL]),
        User.is_active == True
    ).all()

    for recipient in recipients:
        existing = db.query(Notification).filter(
            Notification.user_id == recipient.id,
            Notification.type == "solar_charging",
            Notification.data["lamp_id"].as_integer() == lamp.id,
            Notification.is_read == False
        ).first()

        if not existing:
            area_name = area.name if area else "未知区域"
            team_name = team.name if team else "未分配维修队"
            
            notification = Notification(
                user_id=recipient.id,
                type="solar_charging",
                title=f"太阳能补充充电通知: {lamp.serial_number}",
                message=f"路灯 {lamp.serial_number}（{area_name}）太阳能电量过低，已切换至市电，建议检查太阳能板充电情况。当前电量: {lamp.solar_battery_level}%",
                data={
                    "lamp_id": lamp.id,
                    "serial_number": lamp.serial_number,
                    "solar_battery_level": lamp.solar_battery_level,
                    "area_id": lamp.area_id,
                    "area_name": area_name,
                    "team_id": team.id if team else None,
                    "team_name": team_name,
                    "address": lamp.address
                }
            )
            db.add(notification)

            await manager.send_to_user({
                "type": "solar_charging_alert",
                "data": {
                    "lamp_id": lamp.id,
                    "serial_number": lamp.serial_number,
                    "solar_battery_level": lamp.solar_battery_level,
                    "threshold": settings.SOLAR_LOW_THRESHOLD,
                    "area_id": lamp.area_id,
                    "area_name": area_name,
                    "team_name": team_name,
                    "address": lamp.address,
                    "timestamp": datetime.utcnow().isoformat()
                }
            }, recipient.id)

    db.commit()


async def monitor_solar_battery_all(db: Session) -> list:
    lamps = db.query(Lamp).filter(
        Lamp.power_source.in_([PowerSource.SOLAR, PowerSource.HYBRID])
    ).all()

    switched_lamps = []
    for lamp in lamps:
        result = await check_solar_battery_and_switch(db, lamp.id)
        if result:
            switched_lamps.append(result)

    return switched_lamps
