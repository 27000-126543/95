from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.models.models import (
    DimmingStrategy, StrategyStatus, StrategyExecution,
    Lamp, LampStatus, Area, LampModel, User, ControlMode
)
from app.schemas.schemas import DimmingStrategyCreate, DimmingStrategyUpdate
from app.websocket.manager import manager


def create_strategy(
    db: Session,
    strategy_data: DimmingStrategyCreate,
    user_id: int
) -> DimmingStrategy:
    strategy = DimmingStrategy(
        name=strategy_data.name,
        description=strategy_data.description,
        area_id=strategy_data.area_id,
        model_id=strategy_data.model_id,
        target_brightness=strategy_data.target_brightness,
        start_time=strategy_data.start_time,
        end_time=strategy_data.end_time,
        analysis_data=strategy_data.analysis_data,
        estimated_energy_saving=strategy_data.estimated_energy_saving or 0,
        estimated_saving_rate=strategy_data.estimated_saving_rate or 0,
        status=StrategyStatus.DRAFT,
        created_by=user_id
    )
    db.add(strategy)
    db.commit()
    db.refresh(strategy)
    return strategy


def get_strategies(
    db: Session,
    status: Optional[str] = None,
    area_id: Optional[int] = None,
    created_by: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
) -> List[DimmingStrategy]:
    query = db.query(DimmingStrategy)
    
    if status:
        try:
            status_enum = StrategyStatus(status)
            query = query.filter(DimmingStrategy.status == status_enum)
        except ValueError:
            pass
    if area_id:
        query = query.filter(DimmingStrategy.area_id == area_id)
    if created_by:
        query = query.filter(DimmingStrategy.created_by == created_by)
    
    return query.order_by(DimmingStrategy.created_at.desc()).offset(skip).limit(limit).all()


def get_strategy_by_id(
    db: Session,
    strategy_id: int
) -> Optional[DimmingStrategy]:
    return db.query(DimmingStrategy).filter(DimmingStrategy.id == strategy_id).first()


def update_strategy(
    db: Session,
    strategy_id: int,
    strategy_data: DimmingStrategyUpdate,
    user_id: int
) -> Optional[DimmingStrategy]:
    strategy = get_strategy_by_id(db, strategy_id)
    if not strategy:
        return None
    if strategy.status != StrategyStatus.DRAFT:
        raise ValueError("只能修改草稿状态的策略")
    
    if strategy_data.name is not None:
        strategy.name = strategy_data.name
    if strategy_data.description is not None:
        strategy.description = strategy_data.description
    if strategy_data.target_brightness is not None:
        strategy.target_brightness = strategy_data.target_brightness
    if strategy_data.start_time is not None:
        strategy.start_time = strategy_data.start_time
    if strategy_data.end_time is not None:
        strategy.end_time = strategy_data.end_time
    
    db.commit()
    db.refresh(strategy)
    return strategy


def approve_strategy(
    db: Session,
    strategy_id: int,
    user_id: int,
    approved: bool = True
) -> Optional[DimmingStrategy]:
    strategy = get_strategy_by_id(db, strategy_id)
    if not strategy:
        return None
    if strategy.status != StrategyStatus.DRAFT:
        raise ValueError("只能审批草稿状态的策略")
    
    if approved:
        strategy.status = StrategyStatus.APPROVED
        strategy.approved_by = user_id
        strategy.approved_at = datetime.utcnow()
    else:
        strategy.status = StrategyStatus.REJECTED
        strategy.approved_by = user_id
        strategy.approved_at = datetime.utcnow()
    
    db.commit()
    db.refresh(strategy)
    return strategy


def get_strategy_lamps(
    db: Session,
    strategy: DimmingStrategy
) -> List[Lamp]:
    query = db.query(Lamp).filter(Lamp.status == LampStatus.NORMAL)
    
    if strategy.area_id:
        query = query.filter(Lamp.area_id == strategy.area_id)
    if strategy.model_id:
        query = query.filter(Lamp.model_id == strategy.model_id)
    
    return query.all()


async def execute_strategy(
    db: Session,
    strategy_id: int,
    user_id: int
) -> Dict[str, Any]:
    strategy = get_strategy_by_id(db, strategy_id)
    if not strategy:
        raise ValueError("策略不存在")
    if strategy.status != StrategyStatus.APPROVED:
        raise ValueError("只能执行已审批的策略")
    
    lamps = get_strategy_lamps(db, strategy)
    if not lamps:
        raise ValueError("没有符合条件的路灯")
    
    executions = []
    success_count = 0
    failed_count = 0
    
    for lamp in lamps:
        original_brightness = lamp.brightness
        try:
            lamp.brightness = strategy.target_brightness
            lamp.control_mode = ControlMode.MANUAL
            
            execution = StrategyExecution(
                strategy_id=strategy.id,
                lamp_id=lamp.id,
                original_brightness=original_brightness,
                new_brightness=strategy.target_brightness,
                executed_at=datetime.utcnow(),
                executed_by=user_id,
                status="success",
                message="亮度调整成功"
            )
            db.add(execution)
            executions.append(execution)
            success_count += 1
            
            await manager.send_personal_message({
                "type": "dimming_command",
                "data": {
                    "lamp_id": lamp.id,
                    "serial_number": lamp.serial_number,
                    "original_brightness": original_brightness,
                    "new_brightness": strategy.target_brightness,
                    "reason": f"策略执行: {strategy.name}",
                    "strategy_id": strategy.id,
                    "timestamp": datetime.utcnow().isoformat()
                }
            }, lamp.id)
            
        except Exception as e:
            failed_count += 1
            execution = StrategyExecution(
                strategy_id=strategy.id,
                lamp_id=lamp.id,
                original_brightness=original_brightness,
                new_brightness=original_brightness,
                executed_at=datetime.utcnow(),
                executed_by=user_id,
                status="failed",
                message=str(e)
            )
            db.add(execution)
            executions.append(execution)
    
    strategy.status = StrategyStatus.EXECUTED
    strategy.executed_at = datetime.utcnow()
    db.commit()
    
    await manager.broadcast_dimming_command({
        "type": "strategy_executed",
        "data": {
            "strategy_id": strategy.id,
            "strategy_name": strategy.name,
            "target_brightness": strategy.target_brightness,
            "start_time": strategy.start_time,
            "end_time": strategy.end_time,
            "success_count": success_count,
            "failed_count": failed_count,
            "total_count": len(lamps),
            "executed_by": user_id,
            "timestamp": datetime.utcnow().isoformat()
        }
    })
    
    return {
        "strategy_id": strategy.id,
        "success_count": success_count,
        "failed_count": failed_count,
        "total_count": len(lamps),
        "executions": executions
    }


def get_strategy_executions(
    db: Session,
    strategy_id: Optional[int] = None,
    lamp_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
) -> List[StrategyExecution]:
    query = db.query(StrategyExecution)
    
    if strategy_id:
        query = query.filter(StrategyExecution.strategy_id == strategy_id)
    if lamp_id:
        query = query.filter(StrategyExecution.lamp_id == lamp_id)
    
    return query.order_by(StrategyExecution.executed_at.desc()).offset(skip).limit(limit).all()


def strategy_to_response(db: Session, strategy: DimmingStrategy, include_executions: bool = False) -> Dict[str, Any]:
    area = db.query(Area).filter(Area.id == strategy.area_id).first() if strategy.area_id else None
    model = db.query(LampModel).filter(LampModel.id == strategy.model_id).first() if strategy.model_id else None
    creator = db.query(User).filter(User.id == strategy.created_by).first()
    approver = db.query(User).filter(User.id == strategy.approved_by).first() if strategy.approved_by else None
    lamps = get_strategy_lamps(db, strategy)
    
    response = {
        "id": strategy.id,
        "name": strategy.name,
        "description": strategy.description,
        "area_id": strategy.area_id,
        "area_name": area.name if area else None,
        "model_id": strategy.model_id,
        "model_name": model.name if model else None,
        "target_brightness": strategy.target_brightness,
        "start_time": strategy.start_time,
        "end_time": strategy.end_time,
        "estimated_energy_saving": strategy.estimated_energy_saving,
        "estimated_saving_rate": strategy.estimated_saving_rate,
        "status": strategy.status.value,
        "created_by": strategy.created_by,
        "creator_name": creator.full_name if creator else None,
        "approved_by": strategy.approved_by,
        "approver_name": approver.full_name if approver else None,
        "approved_at": strategy.approved_at,
        "executed_at": strategy.executed_at,
        "created_at": strategy.created_at,
        "lamp_count": len(lamps)
    }
    
    if include_executions:
        executions = get_strategy_executions(db, strategy_id=strategy.id)
        exec_data = []
        for exec in executions:
            lamp = db.query(Lamp).filter(Lamp.id == exec.lamp_id).first()
            exec_data.append({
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
        response["executions"] = exec_data
    
    return response


def delete_strategy(
    db: Session,
    strategy_id: int,
    user_id: int
) -> bool:
    strategy = get_strategy_by_id(db, strategy_id)
    if not strategy:
        return False
    if strategy.status not in [StrategyStatus.DRAFT, StrategyStatus.REJECTED]:
        raise ValueError("只能删除草稿或已拒绝的策略")
    
    db.query(StrategyExecution).filter(StrategyExecution.strategy_id == strategy_id).delete()
    db.delete(strategy)
    db.commit()
    return True
