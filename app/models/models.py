from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Enum, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.database import Base


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    MAINTENANCE = "maintenance"
    SUPERVISOR = "supervisor"
    MUNICIPAL = "municipal"


class LampStatus(str, enum.Enum):
    NORMAL = "normal"
    FAULTY = "faulty"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"
    REPLACEMENT = "replacement"


class FaultType(str, enum.Enum):
    OVER_CURRENT = "over_current"
    OVER_VOLTAGE = "over_voltage"
    UNDER_VOLTAGE = "under_voltage"
    SHORT_CIRCUIT = "short_circuit"
    NO_POWER = "no_power"
    SENSOR_ERROR = "sensor_error"
    COMMUNICATION_ERROR = "communication_error"


class WorkOrderStatus(str, enum.Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ESCALATED = "escalated"
    CANCELLED = "cancelled"


class PowerSource(str, enum.Enum):
    SOLAR = "solar"
    MAINS = "mains"
    HYBRID = "hybrid"


class ControlMode(str, enum.Enum):
    AUTO = "auto"
    MANUAL = "manual"


class TriggerType(str, enum.Enum):
    PEDESTRIAN = "pedestrian"
    VEHICLE = "vehicle"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True)
    email = Column(String(100), unique=True, index=True)
    hashed_password = Column(String(200))
    full_name = Column(String(100))
    phone = Column(String(20))
    role = Column(Enum(UserRole), default=UserRole.MAINTENANCE)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    team_id = Column(Integer, ForeignKey("maintenance_teams.id"), nullable=True)

    team = relationship("MaintenanceTeam", foreign_keys=[team_id], back_populates="members")
    assigned_orders = relationship("WorkOrder", foreign_keys="WorkOrder.assignee_id", back_populates="assignee")
    notifications = relationship("Notification", back_populates="user")


class MaintenanceTeam(Base):
    __tablename__ = "maintenance_teams"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    area_id = Column(Integer, ForeignKey("areas.id"))
    supervisor_id = Column(Integer, ForeignKey("users.id"))
    phone = Column(String(20))
    created_at = Column(DateTime, default=datetime.utcnow)

    area = relationship("Area", back_populates="teams")
    members = relationship("User", foreign_keys="User.team_id", back_populates="team")
    work_orders = relationship("WorkOrder", back_populates="team")
    supervisor = relationship("User", foreign_keys=[supervisor_id])


class Area(Base):
    __tablename__ = "areas"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    code = Column(String(20), unique=True)
    city = Column(String(50))
    district = Column(String(50))
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    teams = relationship("MaintenanceTeam", back_populates="area")
    lamps = relationship("Lamp", back_populates="area")
    reports = relationship("EnergyReport", back_populates="area")


class LampModel(Base):
    __tablename__ = "lamp_models"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    brand = Column(String(50))
    power_watts = Column(Float)
    rated_voltage = Column(Float)
    rated_current = Column(Float)
    lifespan_hours = Column(Integer)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    lamps = relationship("Lamp", back_populates="model")
    inventory = relationship("Inventory", back_populates="lamp_model")


class Lamp(Base):
    __tablename__ = "lamps"

    id = Column(Integer, primary_key=True, index=True)
    serial_number = Column(String(50), unique=True, index=True)
    area_id = Column(Integer, ForeignKey("areas.id"))
    model_id = Column(Integer, ForeignKey("lamp_models.id"))
    latitude = Column(Float)
    longitude = Column(Float)
    address = Column(String(200))
    status = Column(Enum(LampStatus), default=LampStatus.NORMAL)
    brightness = Column(Integer, default=100)
    control_mode = Column(Enum(ControlMode), default=ControlMode.AUTO)
    power_source = Column(Enum(PowerSource), default=PowerSource.HYBRID)
    solar_battery_level = Column(Float, default=100)
    total_operating_hours = Column(Float, default=0)
    installation_date = Column(DateTime)
    last_maintenance = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    area = relationship("Area", back_populates="lamps")
    model = relationship("LampModel", back_populates="lamps")
    sensor_data = relationship("SensorData", back_populates="lamp", order_by="desc(SensorData.timestamp)")
    dimming_records = relationship("DimmingRecord", back_populates="lamp")
    work_orders = relationship("WorkOrder", back_populates="lamp")
    trigger_records = relationship("TriggerRecord", back_populates="lamp")
    energy_records = relationship("EnergyRecord", back_populates="lamp")
    replacement_tasks = relationship("ReplacementTask", back_populates="lamp")


class SensorData(Base):
    __tablename__ = "sensor_data"

    id = Column(Integer, primary_key=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    light_intensity = Column(Float)
    voltage = Column(Float)
    current = Column(Float)
    power = Column(Float)
    power_factor = Column(Float)
    temperature = Column(Float)
    solar_battery_level = Column(Float)
    solar_charging_current = Column(Float)
    is_over_current = Column(Boolean, default=False)
    is_over_voltage = Column(Boolean, default=False)
    is_under_voltage = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    lamp = relationship("Lamp", back_populates="sensor_data")


class DimmingRecord(Base):
    __tablename__ = "dimming_records"

    id = Column(Integer, primary_key=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    timestamp = Column(DateTime, default=datetime.utcnow)
    previous_brightness = Column(Integer)
    new_brightness = Column(Integer)
    control_mode = Column(Enum(ControlMode))
    reason = Column(String(200))
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lamp = relationship("Lamp", back_populates="dimming_records")
    operator = relationship("User", foreign_keys=[operator_id])


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_no = Column(String(30), unique=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    fault_type = Column(Enum(FaultType))
    fault_description = Column(Text)
    status = Column(Enum(WorkOrderStatus), default=WorkOrderStatus.PENDING)
    severity = Column(Integer, default=1)
    team_id = Column(Integer, ForeignKey("maintenance_teams.id"), nullable=True)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    assigned_at = Column(DateTime, nullable=True)
    accepted_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    resolution = Column(Text, nullable=True)
    is_escalated = Column(Boolean, default=False)
    escalated_at = Column(DateTime, nullable=True)
    escalated_to = Column(Integer, ForeignKey("users.id"), nullable=True)

    lamp = relationship("Lamp", back_populates="work_orders")
    team = relationship("MaintenanceTeam", back_populates="work_orders")
    assignee = relationship("User", foreign_keys=[assignee_id], back_populates="assigned_orders")
    escalated_supervisor = relationship("User", foreign_keys=[escalated_to])


class TriggerRecord(Base):
    __tablename__ = "trigger_records"

    id = Column(Integer, primary_key=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    trigger_type = Column(Enum(TriggerType))
    trigger_time = Column(DateTime, default=datetime.utcnow)
    previous_brightness = Column(Integer)
    triggered_brightness = Column(Integer)
    duration_seconds = Column(Integer)
    energy_consumed = Column(Float, default=0)
    restored_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lamp = relationship("Lamp", back_populates="trigger_records")


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    lamp_model_id = Column(Integer, ForeignKey("lamp_models.id"))
    quantity = Column(Integer, default=0)
    minimum_stock = Column(Integer, default=10)
    location = Column(String(100))
    batch_no = Column(String(50))
    expiry_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    lamp_model = relationship("LampModel", back_populates="inventory")


class ReplacementTask(Base):
    __tablename__ = "replacement_tasks"

    id = Column(Integer, primary_key=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    lamp_model_id = Column(Integer, ForeignKey("lamp_models.id"))
    inventory_id = Column(Integer, ForeignKey("inventory.id"), nullable=True)
    reason = Column(String(200))
    status = Column(String(20), default="pending")
    team_id = Column(Integer, ForeignKey("maintenance_teams.id"), nullable=True)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    scheduled_date = Column(DateTime, nullable=True)
    completed_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lamp = relationship("Lamp", back_populates="replacement_tasks")
    lamp_model_rel = relationship("LampModel")
    inventory = relationship("Inventory")


class EnergyRecord(Base):
    __tablename__ = "energy_records"

    id = Column(Integer, primary_key=True, index=True)
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    power_consumed = Column(Float)
    solar_energy_used = Column(Float)
    mains_energy_used = Column(Float)
    brightness = Column(Integer)
    power_source = Column(Enum(PowerSource))
    created_at = Column(DateTime, default=datetime.utcnow)

    lamp = relationship("Lamp", back_populates="energy_records")


class EnergyReport(Base):
    __tablename__ = "energy_reports"

    id = Column(Integer, primary_key=True, index=True)
    area_id = Column(Integer, ForeignKey("areas.id"))
    model_id = Column(Integer, ForeignKey("lamp_models.id"), nullable=True)
    report_date = Column(DateTime, index=True)
    total_energy_consumed = Column(Float, default=0)
    solar_energy_contribution = Column(Float, default=0)
    energy_saved = Column(Float, default=0)
    energy_saving_rate = Column(Float, default=0)
    fault_count = Column(Integer, default=0)
    fault_rate = Column(Float, default=0)
    lamp_count = Column(Integer, default=0)
    avg_brightness = Column(Float, default=0)
    trigger_count = Column(Integer, default=0)
    peak_power = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    area = relationship("Area", back_populates="reports")
    lamp_model = relationship("LampModel")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    type = Column(String(50))
    title = Column(String(200))
    message = Column(Text)
    data = Column(JSON, nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="notifications")


class WebSocketConnection(Base):
    __tablename__ = "websocket_connections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    client_id = Column(String(100), unique=True)
    connected_at = Column(DateTime, default=datetime.utcnow)
    disconnected_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)


class StrategyStatus(enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    EXECUTED = "executed"
    REJECTED = "rejected"


class DimmingStrategy(Base):
    __tablename__ = "dimming_strategies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200))
    description = Column(Text, nullable=True)
    area_id = Column(Integer, ForeignKey("areas.id"), nullable=True)
    model_id = Column(Integer, ForeignKey("lamp_models.id"), nullable=True)
    target_brightness = Column(Integer)
    start_time = Column(String(20), default="00:00")
    end_time = Column(String(20), default="05:00")
    analysis_data = Column(JSON, nullable=True)
    estimated_energy_saving = Column(Float, default=0)
    estimated_saving_rate = Column(Float, default=0)
    status = Column(Enum(StrategyStatus), default=StrategyStatus.DRAFT)
    created_by = Column(Integer, ForeignKey("users.id"))
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    area = relationship("Area", foreign_keys=[area_id])
    lamp_model = relationship("LampModel", foreign_keys=[model_id])
    creator = relationship("User", foreign_keys=[created_by])
    approver = relationship("User", foreign_keys=[approved_by])
    executions = relationship("StrategyExecution", back_populates="strategy")


class StrategyExecution(Base):
    __tablename__ = "strategy_executions"

    id = Column(Integer, primary_key=True, index=True)
    strategy_id = Column(Integer, ForeignKey("dimming_strategies.id"))
    lamp_id = Column(Integer, ForeignKey("lamps.id"))
    original_brightness = Column(Integer)
    new_brightness = Column(Integer)
    executed_at = Column(DateTime, default=datetime.utcnow)
    executed_by = Column(Integer, ForeignKey("users.id"))
    status = Column(String(50), default="success")
    message = Column(Text, nullable=True)

    strategy = relationship("DimmingStrategy", back_populates="executions")
    lamp = relationship("Lamp")
    executor = relationship("User", foreign_keys=[executed_by])
