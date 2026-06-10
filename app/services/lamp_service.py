from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional, List
from app.models.models import (
    Lamp, SensorData, DimmingRecord, LampModel, LampStatus,
    ControlMode, PowerSource, Area, TriggerRecord, TriggerType,
    EnergyRecord
)
from app.schemas.schemas import (
    SensorDataCreate, DimmingControl, TriggerRecordCreate,
    LampBrightnessResponse
)
from app.config import settings
from app.utils.helpers import (
    calculate_auto_brightness, check_voltage_anomaly, check_current_anomaly,
    calculate_energy_consumed
)
from app.websocket.manager import manager


async def process_sensor_data(db: Session, sensor_data: SensorDataCreate) -> SensorData:
    lamp = db.query(Lamp).filter(Lamp.id == sensor_data.lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {sensor_data.lamp_id} 不存在")

    lamp_model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
    if not lamp_model:
        raise ValueError(f"灯具型号不存在")

    voltage_anomaly, voltage_type = check_voltage_anomaly(sensor_data.voltage, lamp_model.rated_voltage)
    current_anomaly, current_type = check_current_anomaly(sensor_data.current, lamp_model.rated_current)

    power = sensor_data.power or (sensor_data.voltage * sensor_data.current)
    
    sensor_record = SensorData(
        lamp_id=sensor_data.lamp_id,
        timestamp=datetime.utcnow(),
        light_intensity=sensor_data.light_intensity,
        voltage=sensor_data.voltage,
        current=sensor_data.current,
        power=power,
        power_factor=sensor_data.power_factor,
        temperature=sensor_data.temperature,
        solar_battery_level=sensor_data.solar_battery_level or lamp.solar_battery_level,
        solar_charging_current=sensor_data.solar_charging_current,
        is_over_current=current_type == "over_current",
        is_over_voltage=voltage_type == "over_voltage",
        is_under_voltage=voltage_type == "under_voltage"
    )
    db.add(sensor_record)

    if sensor_data.solar_battery_level is not None:
        lamp.solar_battery_level = sensor_data.solar_battery_level

    energy_record = EnergyRecord(
        lamp_id=lamp.id,
        timestamp=datetime.utcnow(),
        power_consumed=power / 1000,
        solar_energy_used=power / 1000 * 0.6 if lamp.power_source in [PowerSource.SOLAR, PowerSource.HYBRID] else 0,
        mains_energy_used=power / 1000 * 0.4 if lamp.power_source in [PowerSource.MAINS, PowerSource.HYBRID] else power / 1000,
        brightness=lamp.brightness,
        power_source=lamp.power_source
    )
    db.add(energy_record)

    lamp.total_operating_hours += 1/60

    await manager.broadcast_sensor_data({
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "voltage": sensor_data.voltage,
        "current": sensor_data.current,
        "power": power,
        "light_intensity": sensor_data.light_intensity,
        "solar_battery_level": sensor_data.solar_battery_level,
        "timestamp": datetime.utcnow().isoformat()
    })

    if lamp.control_mode == ControlMode.AUTO:
        await adjust_brightness_auto(db, lamp, sensor_data.light_intensity)

    from app.services.fault_service import check_and_create_fault_order
    anomalies = []
    if voltage_anomaly:
        anomalies.append(voltage_type)
    if current_anomaly:
        anomalies.append(current_type)
    
    for anomaly in anomalies:
        await check_and_create_fault_order(db, lamp.id, anomaly)

    if sensor_data.solar_battery_level is not None:
        from app.services.power_service import check_solar_battery_and_switch
        await check_solar_battery_and_switch(db, lamp.id)

    area = db.query(Area).filter(Area.id == lamp.area_id).first()
    area_name = area.name if area else "未知区域"
    
    baseline_power = lamp_model.power_watts if lamp_model else power
    energy_saved = max(0, (baseline_power / 1000) - energy_record.power_consumed)
    energy_saving_rate = (energy_saved / (baseline_power / 1000) * 100) if baseline_power > 0 else 0
    
    await manager.broadcast_energy_data({
        "type": "realtime_energy",
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "area_id": lamp.area_id,
        "area_name": area_name,
        "model_id": lamp.model_id,
        "model_name": lamp_model.name if lamp_model else "未知型号",
        "power_consumed": energy_record.power_consumed,
        "solar_energy_used": energy_record.solar_energy_used,
        "mains_energy_used": energy_record.mains_energy_used,
        "brightness": energy_record.brightness,
        "power_source": energy_record.power_source.value if energy_record.power_source else None,
        "energy_saved": round(energy_saved, 4),
        "energy_saving_rate": round(energy_saving_rate, 2),
        "total_operating_hours": round(lamp.total_operating_hours, 2),
        "timestamp": energy_record.timestamp.isoformat()
    })

    db.commit()
    db.refresh(sensor_record)
    return sensor_record


async def adjust_brightness_auto(db: Session, lamp: Lamp, light_intensity: float) -> Lamp:
    if lamp.status != LampStatus.NORMAL or lamp.control_mode != ControlMode.AUTO:
        return lamp

    new_brightness = calculate_auto_brightness(light_intensity)
    
    if new_brightness != lamp.brightness:
        dimming_record = DimmingRecord(
            lamp_id=lamp.id,
            timestamp=datetime.utcnow(),
            previous_brightness=lamp.brightness,
            new_brightness=new_brightness,
            control_mode=ControlMode.AUTO,
            reason=f"光照强度 {light_intensity} lux 自动调节"
        )
        db.add(dimming_record)
        lamp.brightness = new_brightness

        await manager.broadcast_dimming_command({
            "lamp_id": lamp.id,
            "serial_number": lamp.serial_number,
            "previous_brightness": dimming_record.previous_brightness,
            "new_brightness": new_brightness,
            "control_mode": "auto",
            "reason": dimming_record.reason,
            "timestamp": datetime.utcnow().isoformat()
        })

    return lamp


async def manual_control_brightness(
    db: Session,
    dimming: DimmingControl,
    operator_id: int
) -> LampBrightnessResponse:
    lamp = db.query(Lamp).filter(Lamp.id == dimming.lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {dimming.lamp_id} 不存在")

    previous_brightness = lamp.brightness
    lamp.brightness = dimming.brightness
    lamp.control_mode = ControlMode.MANUAL

    dimming_record = DimmingRecord(
        lamp_id=lamp.id,
        timestamp=datetime.utcnow(),
        previous_brightness=previous_brightness,
        new_brightness=dimming.brightness,
        control_mode=ControlMode.MANUAL,
        reason=dimming.reason or "手动调控",
        operator_id=operator_id
    )
    db.add(dimming_record)
    db.commit()
    db.refresh(lamp)

    await manager.broadcast_dimming_command({
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "previous_brightness": previous_brightness,
        "new_brightness": dimming.brightness,
        "control_mode": "manual",
        "reason": dimming.reason or "手动调控",
        "operator_id": operator_id,
        "timestamp": datetime.utcnow().isoformat()
    })

    return LampBrightnessResponse(
        lamp_id=lamp.id,
        brightness=dimming.brightness,
        control_mode=ControlMode.MANUAL,
        reason=dimming.reason or "手动调控",
        timestamp=datetime.utcnow()
    )


async def set_auto_mode(db: Session, lamp_id: int) -> LampBrightnessResponse:
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {lamp_id} 不存在")

    lamp.control_mode = ControlMode.AUTO
    
    latest_sensor = db.query(SensorData).filter(
        SensorData.lamp_id == lamp_id
    ).order_by(SensorData.timestamp.desc()).first()
    
    if latest_sensor:
        await adjust_brightness_auto(db, lamp, latest_sensor.light_intensity)

    db.commit()
    db.refresh(lamp)

    return LampBrightnessResponse(
        lamp_id=lamp.id,
        brightness=lamp.brightness,
        control_mode=ControlMode.AUTO,
        reason="切换至自动模式",
        timestamp=datetime.utcnow()
    )


async def handle_trigger(
    db: Session,
    trigger: TriggerRecordCreate
) -> TriggerRecord:
    lamp = db.query(Lamp).filter(Lamp.id == trigger.lamp_id).first()
    if not lamp:
        raise ValueError(f"路灯ID {trigger.lamp_id} 不存在")

    if lamp.status != LampStatus.NORMAL:
        raise ValueError(f"路灯状态异常，无法触发增亮")

    previous_brightness = lamp.brightness
    lamp.brightness = trigger.triggered_brightness

    trigger_record = TriggerRecord(
        lamp_id=trigger.lamp_id,
        trigger_type=trigger.trigger_type,
        trigger_time=datetime.utcnow(),
        previous_brightness=previous_brightness,
        triggered_brightness=trigger.triggered_brightness,
        duration_seconds=trigger.duration_seconds
    )
    db.add(trigger_record)

    dimming_record = DimmingRecord(
        lamp_id=trigger.lamp_id,
        timestamp=datetime.utcnow(),
        previous_brightness=previous_brightness,
        new_brightness=trigger.triggered_brightness,
        control_mode=ControlMode.AUTO,
        reason=f"{trigger.trigger_type.value}感应触发增亮"
    )
    db.add(dimming_record)

    db.commit()
    db.refresh(trigger_record)

    await manager.broadcast_trigger_event({
        "trigger_id": trigger_record.id,
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "trigger_type": trigger.trigger_type.value,
        "previous_brightness": previous_brightness,
        "triggered_brightness": trigger.triggered_brightness,
        "duration_seconds": trigger.duration_seconds,
        "timestamp": datetime.utcnow().isoformat()
    })

    return trigger_record


async def restore_brightness_after_trigger(db: Session, trigger_id: int):
    trigger = db.query(TriggerRecord).filter(TriggerRecord.id == trigger_id).first()
    if not trigger or trigger.restored_at:
        return

    lamp = db.query(Lamp).filter(Lamp.id == trigger.lamp_id).first()
    if not lamp:
        return

    lamp_model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
    power_watts = lamp_model.power_watts if lamp_model else 100
    
    extra_energy = calculate_energy_consumed(
        power_watts * (trigger.triggered_brightness - trigger.previous_brightness) / 100,
        trigger.duration_seconds
    )
    trigger.energy_consumed = extra_energy

    trigger.restored_at = datetime.utcnow()
    lamp.brightness = trigger.previous_brightness

    dimming_record = DimmingRecord(
        lamp_id=trigger.lamp_id,
        timestamp=datetime.utcnow(),
        previous_brightness=trigger.triggered_brightness,
        new_brightness=trigger.previous_brightness,
        control_mode=ControlMode.AUTO,
        reason=f"触发增亮结束，恢复亮度"
    )
    db.add(dimming_record)

    db.commit()

    await manager.broadcast_dimming_command({
        "lamp_id": lamp.id,
        "serial_number": lamp.serial_number,
        "previous_brightness": trigger.triggered_brightness,
        "new_brightness": trigger.previous_brightness,
        "control_mode": "auto",
        "reason": "触发增亮结束，恢复亮度",
        "timestamp": datetime.utcnow().isoformat()
    })


async def check_lamp_lifespan(db: Session) -> List[int]:
    lamps_needing_replacement = []
    lamps = db.query(Lamp).filter(
        Lamp.status == LampStatus.NORMAL
    ).all()

    for lamp in lamps:
        lamp_model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
        if not lamp_model:
            continue

        lifespan_threshold = lamp_model.lifespan_hours * 0.9
        if lamp.total_operating_hours >= lifespan_threshold:
            from app.services.replacement_service import create_replacement_task
            task = await create_replacement_task(
                db,
                lamp_id=lamp.id,
                lamp_model_id=lamp.model_id,
                reason=f"累计使用时长 {lamp.total_operating_hours:.1f} 小时，接近寿命阈值 {lamp_model.lifespan_hours} 小时"
            )
            lamps_needing_replacement.append(lamp.id)
            lamp.status = LampStatus.REPLACEMENT

    db.commit()
    return lamps_needing_replacement
