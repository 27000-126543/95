from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.models.models import (
    UserRole, LampStatus, FaultType, WorkOrderStatus,
    PowerSource, ControlMode, TriggerType
)


class UserBase(BaseModel):
    username: str
    email: EmailStr
    full_name: str
    phone: Optional[str] = None
    role: UserRole = UserRole.MAINTENANCE


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None


class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    team_id: Optional[int] = None

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    username: Optional[str] = None


class AreaBase(BaseModel):
    name: str
    code: str
    city: str
    district: str
    description: Optional[str] = None


class AreaCreate(AreaBase):
    pass


class AreaResponse(AreaBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class LampModelBase(BaseModel):
    name: str
    brand: str
    power_watts: float
    rated_voltage: float
    rated_current: float
    lifespan_hours: int
    description: Optional[str] = None


class LampModelCreate(LampModelBase):
    pass


class LampModelResponse(LampModelBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class LampBase(BaseModel):
    model_config = {"protected_namespaces": ()}
    
    serial_number: str
    area_id: int
    model_id: int
    latitude: float
    longitude: float
    address: str
    installation_date: Optional[datetime] = None


class LampCreate(LampBase):
    pass


class LampUpdate(BaseModel):
    model_config = {"protected_namespaces": ()}
    
    area_id: Optional[int] = None
    model_id: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    status: Optional[LampStatus] = None
    control_mode: Optional[ControlMode] = None
    power_source: Optional[PowerSource] = None


class LampResponse(LampBase):
    id: int
    status: LampStatus
    brightness: int
    control_mode: ControlMode
    power_source: PowerSource
    solar_battery_level: float
    total_operating_hours: float
    last_maintenance: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SensorDataCreate(BaseModel):
    lamp_id: int
    light_intensity: float
    voltage: float
    current: float
    power: Optional[float] = None
    power_factor: Optional[float] = None
    temperature: Optional[float] = None
    solar_battery_level: Optional[float] = None
    solar_charging_current: Optional[float] = None


class SensorDataResponse(BaseModel):
    id: int
    lamp_id: int
    timestamp: datetime
    light_intensity: float
    voltage: float
    current: float
    power: Optional[float] = None
    temperature: Optional[float] = None
    solar_battery_level: Optional[float] = None
    is_over_current: bool
    is_over_voltage: bool
    is_under_voltage: bool

    class Config:
        from_attributes = True


class DimmingControl(BaseModel):
    lamp_id: int
    brightness: int = Field(ge=0, le=100)
    reason: Optional[str] = None


class ManualDimmingRequest(BaseModel):
    brightness: int = Field(ge=0, le=100)
    reason: Optional[str] = None


class DimmingRecordResponse(BaseModel):
    id: int
    lamp_id: int
    timestamp: datetime
    previous_brightness: int
    new_brightness: int
    control_mode: ControlMode
    reason: Optional[str] = None
    operator_id: Optional[int] = None

    class Config:
        from_attributes = True


class WorkOrderCreate(BaseModel):
    lamp_id: int
    fault_type: FaultType
    fault_description: str
    severity: int = Field(ge=1, le=5, default=1)


class WorkOrderUpdate(BaseModel):
    status: Optional[WorkOrderStatus] = None
    assignee_id: Optional[int] = None
    resolution: Optional[str] = None


class WorkOrderResponse(BaseModel):
    id: int
    order_no: str
    lamp_id: int
    fault_type: FaultType
    fault_description: str
    status: WorkOrderStatus
    severity: int
    team_id: Optional[int] = None
    assignee_id: Optional[int] = None
    created_at: datetime
    assigned_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    is_escalated: bool
    escalated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TriggerRequest(BaseModel):
    trigger_type: TriggerType
    triggered_brightness: int = 100
    duration_seconds: int = 300


class TriggerRecordCreate(BaseModel):
    lamp_id: int
    trigger_type: TriggerType
    triggered_brightness: int = 100
    duration_seconds: int = 300


class TriggerRecordResponse(BaseModel):
    id: int
    lamp_id: int
    trigger_type: TriggerType
    trigger_time: datetime
    previous_brightness: int
    triggered_brightness: int
    duration_seconds: int
    energy_consumed: float
    restored_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class InventoryBase(BaseModel):
    lamp_model_id: int
    quantity: int = 0
    minimum_stock: int = 10
    location: str
    batch_no: Optional[str] = None


class InventoryCreate(InventoryBase):
    pass


class InventoryResponse(InventoryBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ReplacementTaskResponse(BaseModel):
    id: int
    lamp_id: int
    lamp_model_id: int
    reason: str
    status: str
    team_id: Optional[int] = None
    assignee_id: Optional[int] = None
    scheduled_date: Optional[datetime] = None
    completed_date: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class EnergyRecordResponse(BaseModel):
    id: int
    lamp_id: int
    timestamp: datetime
    power_consumed: float
    solar_energy_used: float
    mains_energy_used: float
    brightness: int
    power_source: PowerSource

    class Config:
        from_attributes = True


class EnergyReportResponse(BaseModel):
    model_config = {"protected_namespaces": (), "from_attributes": True}
    id: int
    area_id: int
    model_id: Optional[int] = None
    report_date: datetime
    total_energy_consumed: float
    solar_energy_contribution: float
    energy_saved: float
    energy_saving_rate: float
    fault_count: int
    fault_rate: float
    lamp_count: int
    avg_brightness: float
    trigger_count: int
    peak_power: float
    created_at: datetime


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    type: str
    title: str
    message: str
    data: Optional[Dict[str, Any]] = None
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PowerSourceSwitchResponse(BaseModel):
    lamp_id: int
    previous_source: PowerSource
    new_source: PowerSource
    reason: str
    timestamp: datetime


class LampBrightnessResponse(BaseModel):
    lamp_id: int
    brightness: int
    control_mode: ControlMode
    reason: str
    timestamp: datetime


class MaintenanceTeamBase(BaseModel):
    name: str
    area_id: int
    supervisor_id: int
    phone: str


class MaintenanceTeamCreate(MaintenanceTeamBase):
    pass


class MaintenanceTeamResponse(MaintenanceTeamBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class RealTimeData(BaseModel):
    type: str
    data: Dict[str, Any]
    timestamp: datetime


class EnergyTrendItem(BaseModel):
    period: str
    period_start: datetime
    period_end: datetime
    total_energy_consumed: float
    solar_energy_used: float
    solar_ratio: float
    energy_saved: float
    energy_saving_rate: float
    fault_count: int
    lamp_count: int
    trigger_count: int
    avg_brightness: float
    area_id: Optional[int] = None
    area_name: Optional[str] = None
    model_id: Optional[int] = None
    model_name: Optional[str] = None
    yoy_change: Optional[float] = None
    mom_change: Optional[float] = None


class EnergyTrendResponse(BaseModel):
    granularity: str
    start_date: datetime
    end_date: datetime
    data: List[EnergyTrendItem]
    summary: Dict[str, Any]


class ScheduleRecommendationItem(BaseModel):
    area_id: int
    area_name: str
    model_id: Optional[int] = None
    model_name: Optional[str] = None
    lamp_count: int
    current_avg_brightness: float
    recommended_brightness: int
    start_time: str
    end_time: str
    reason: str
    trigger_frequency: str
    fault_rate: float
    avg_light_intensity: float
    estimated_energy_saving: float
    estimated_saving_rate: float
    priority: str


class ScheduleRecommendationResponse(BaseModel):
    analysis_period: Dict[str, Any]
    recommendations: List[ScheduleRecommendationItem]
    total_estimated_saving: float
    summary: Dict[str, Any]


class DimmingStrategyCreate(BaseModel):
    name: str
    description: Optional[str] = None
    area_id: Optional[int] = None
    model_id: Optional[int] = None
    target_brightness: int
    start_time: str = "00:00"
    end_time: str = "05:00"
    analysis_data: Optional[Dict[str, Any]] = None
    estimated_energy_saving: Optional[float] = 0
    estimated_saving_rate: Optional[float] = 0


class DimmingStrategyUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    target_brightness: Optional[int] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class StrategyExecutionItem(BaseModel):
    id: int
    lamp_id: int
    serial_number: str
    address: str
    original_brightness: int
    new_brightness: int
    executed_at: datetime
    status: str
    message: Optional[str] = None


class DimmingStrategyResponse(BaseModel):
    model_config = {"protected_namespaces": (), "from_attributes": True}
    id: int
    name: str
    description: Optional[str] = None
    area_id: Optional[int] = None
    area_name: Optional[str] = None
    model_id: Optional[int] = None
    model_name: Optional[str] = None
    target_brightness: int
    start_time: str
    end_time: str
    estimated_energy_saving: float
    estimated_saving_rate: float
    status: str
    created_by: int
    creator_name: Optional[str] = None
    approved_by: Optional[int] = None
    approver_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    created_at: datetime
    lamp_count: Optional[int] = None
    executions: Optional[List[StrategyExecutionItem]] = None


class StrategyExecuteRequest(BaseModel):
    strategy_id: int
