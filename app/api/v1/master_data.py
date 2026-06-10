from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app.models.models import (
    User, UserRole, Area, LampModel, Inventory,
    MaintenanceTeam, Notification
)
from app.schemas.schemas import (
    AreaCreate, AreaResponse, LampModelCreate, LampModelResponse,
    InventoryCreate, InventoryResponse,
    MaintenanceTeamCreate, MaintenanceTeamResponse,
    NotificationResponse, UserUpdate, UserResponse
)
from app.utils.security import get_current_user, require_roles

router = APIRouter(prefix="/master", tags=["基础数据"])


@router.get("/areas", response_model=List[AreaResponse])
def list_areas(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    return db.query(Area).offset(skip).limit(limit).all()


@router.post("/areas", response_model=AreaResponse, status_code=status.HTTP_201_CREATED)
def create_area(
    area_data: AreaCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    existing = db.query(Area).filter(Area.code == area_data.code).first()
    if existing:
        raise HTTPException(status_code=400, detail="区域代码已存在")
    
    area = Area(**area_data.model_dump())
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.put("/areas/{area_id}", response_model=AreaResponse)
def update_area(
    area_id: int,
    area_data: AreaCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    area = db.query(Area).filter(Area.id == area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="区域不存在")
    
    for key, value in area_data.model_dump().items():
        setattr(area, key, value)
    
    db.commit()
    db.refresh(area)
    return area


@router.delete("/areas/{area_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_area(
    area_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    area = db.query(Area).filter(Area.id == area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="区域不存在")
    
    db.delete(area)
    db.commit()
    return None


@router.get("/lamp-models", response_model=List[LampModelResponse])
def list_lamp_models(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR))
):
    return db.query(LampModel).offset(skip).limit(limit).all()


@router.post("/lamp-models", response_model=LampModelResponse, status_code=status.HTTP_201_CREATED)
def create_lamp_model(
    model_data: LampModelCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    model = LampModel(**model_data.model_dump())
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


@router.put("/lamp-models/{model_id}", response_model=LampModelResponse)
def update_lamp_model(
    model_id: int,
    model_data: LampModelCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    model = db.query(LampModel).filter(LampModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="灯具型号不存在")
    
    for key, value in model_data.model_dump().items():
        setattr(model, key, value)
    
    db.commit()
    db.refresh(model)
    return model


@router.get("/inventory", response_model=List[InventoryResponse])
def list_inventory(
    lamp_model_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MAINTENANCE, UserRole.SUPERVISOR))
):
    query = db.query(Inventory)
    if lamp_model_id:
        query = query.filter(Inventory.lamp_model_id == lamp_model_id)
    return query.offset(skip).limit(limit).all()


@router.post("/inventory", response_model=InventoryResponse, status_code=status.HTTP_201_CREATED)
def create_inventory(
    inventory_data: InventoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    inventory = Inventory(**inventory_data.model_dump())
    db.add(inventory)
    db.commit()
    db.refresh(inventory)
    return inventory


@router.put("/inventory/{inventory_id}", response_model=InventoryResponse)
def update_inventory(
    inventory_id: int,
    quantity: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR))
):
    inventory = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if not inventory:
        raise HTTPException(status_code=404, detail="库存记录不存在")
    
    inventory.quantity = quantity
    db.commit()
    db.refresh(inventory)
    return inventory


@router.get("/teams", response_model=List[MaintenanceTeamResponse])
def list_teams(
    area_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR))
):
    query = db.query(MaintenanceTeam)
    if area_id:
        query = query.filter(MaintenanceTeam.area_id == area_id)
    return query.offset(skip).limit(limit).all()


@router.post("/teams", response_model=MaintenanceTeamResponse, status_code=status.HTTP_201_CREATED)
def create_team(
    team_data: MaintenanceTeamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    team = MaintenanceTeam(**team_data.model_dump())
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


@router.get("/users", response_model=List[UserResponse])
def list_users(
    role: Optional[UserRole] = None,
    team_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPERVISOR))
):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if team_id:
        query = query.filter(User.team_id == team_id)
    return query.offset(skip).limit(limit).all()


@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN))
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    
    for key, value in user_data.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    
    db.commit()
    db.refresh(user)
    return user


@router.get("/notifications", response_model=List[NotificationResponse])
def list_notifications(
    is_read: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Notification).filter(Notification.user_id == current_user.id)
    if is_read is not None:
        query = query.filter(Notification.is_read == is_read)
    return query.order_by(Notification.created_at.desc()).offset(skip).limit(limit).all()


@router.put("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id
    ).first()
    if not notification:
        raise HTTPException(status_code=404, detail="通知不存在")
    
    notification.is_read = True
    db.commit()
    return {"message": "已标记为已读"}


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"message": "所有通知已标记为已读"}
