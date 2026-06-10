from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.models.models import User, UserRole, Lamp, LampStatus, ControlMode, DimmingRecord, SensorData
from app.schemas.schemas import (
    LampCreate, LampUpdate, LampResponse, SensorDataCreate, SensorDataResponse,
    DimmingControl, LampBrightnessResponse, DimmingRecordResponse,
    TriggerRecordCreate, TriggerRecordResponse, PowerSourceSwitchResponse,
    ManualDimmingRequest, TriggerRequest
)
from app.utils.security import get_current_user, require_roles
from app.services.lamp_service import (
    process_sensor_data, manual_control_brightness, set_auto_mode, handle_trigger
)
from app.services.power_service import check_solar_battery_and_switch

router = APIRouter(prefix="/lamps", tags=["路灯管理"])


@router.get("", response_model=List[LampResponse])
def get_lamps(
    area_id: Optional[int] = None,
    status: Optional[LampStatus] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    query = db.query(Lamp)
    if area_id:
        query = query.filter(Lamp.area_id == area_id)
    if status:
        query = query.filter(Lamp.status == status)
    return query.offset(skip).limit(limit).all()


@router.get("/{lamp_id}", response_model=LampResponse)
def get_lamp(
    lamp_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    return lamp


@router.post("", response_model=LampResponse, status_code=status.HTTP_201_CREATED)
def create_lamp(
    lamp_data: LampCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    existing = db.query(Lamp).filter(Lamp.serial_number == lamp_data.serial_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="设备序列号已存在")
    
    lamp = Lamp(**lamp_data.model_dump())
    db.add(lamp)
    db.commit()
    db.refresh(lamp)
    return lamp


@router.put("/{lamp_id}", response_model=LampResponse)
def update_lamp(
    lamp_id: int,
    lamp_data: LampUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    
    for key, value in lamp_data.model_dump(exclude_unset=True).items():
        setattr(lamp, key, value)
    
    db.commit()
    db.refresh(lamp)
    return lamp


@router.delete("/{lamp_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lamp(
    lamp_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    
    db.delete(lamp)
    db.commit()
    return None


@router.post("/sensor-data", response_model=SensorDataResponse)
async def upload_sensor_data(
    sensor_data: SensorDataCreate,
    db: Session = Depends(get_db)
):
    try:
        result = await process_sensor_data(db, sensor_data)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{lamp_id}/sensor-data", response_model=List[SensorDataResponse])
def get_sensor_data(
    lamp_id: int,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    
    from app.models.models import SensorData
    query = db.query(SensorData).filter(SensorData.lamp_id == lamp_id)
    if start_time:
        query = query.filter(SensorData.timestamp >= start_time)
    if end_time:
        query = query.filter(SensorData.timestamp <= end_time)
    
    return query.order_by(SensorData.timestamp.desc()).offset(skip).limit(limit).all()


@router.post("/{lamp_id}/manual-dimming", response_model=LampBrightnessResponse)
async def control_brightness(
    lamp_id: int,
    dimming: ManualDimmingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    try:
        dimming_data = DimmingControl(lamp_id=lamp_id, brightness=dimming.brightness, reason=dimming.reason)
        result = await manual_control_brightness(db, dimming_data, current_user.id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{lamp_id}/auto-mode", response_model=LampBrightnessResponse)
async def enable_auto_mode(
    lamp_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    try:
        result = await set_auto_mode(db, lamp_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{lamp_id}/dimming-records", response_model=List[DimmingRecordResponse])
def get_dimming_records(
    lamp_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    
    return db.query(DimmingRecord).filter(
        DimmingRecord.lamp_id == lamp_id
    ).order_by(DimmingRecord.timestamp.desc()).offset(skip).limit(limit).all()


@router.post("/{lamp_id}/trigger", response_model=TriggerRecordResponse)
async def trigger_brightness(
    lamp_id: int,
    trigger: TriggerRequest,
    db: Session = Depends(get_db)
):
    try:
        trigger_data = TriggerRecordCreate(
            lamp_id=lamp_id, 
            trigger_type=trigger.trigger_type,
            triggered_brightness=trigger.triggered_brightness,
            duration_seconds=trigger.duration_seconds
        )
        result = await handle_trigger(db, trigger_data)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{lamp_id}/trigger-records", response_model=List[TriggerRecordResponse])
def get_trigger_records(
    lamp_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR, UserRole.MUNICIPAL))
):
    lamp = db.query(Lamp).filter(Lamp.id == lamp_id).first()
    if not lamp:
        raise HTTPException(status_code=404, detail="路灯不存在")
    
    from app.models.models import TriggerRecord
    return db.query(TriggerRecord).filter(
        TriggerRecord.lamp_id == lamp_id
    ).order_by(TriggerRecord.trigger_time.desc()).offset(skip).limit(limit).all()


@router.post("/{lamp_id}/check-power", response_model=PowerSourceSwitchResponse)
async def check_and_switch_power(
    lamp_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR, UserRole.MAINTENANCE))
):
    result = await check_solar_battery_and_switch(db, lamp_id)
    if not result:
        raise HTTPException(status_code=200, detail="无需切换电源")
    return result
