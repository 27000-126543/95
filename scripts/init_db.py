import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session
from datetime import datetime

from app.database import engine, Base, SessionLocal
from app.models.models import (
    User, UserRole, Area, LampModel, Inventory,
    MaintenanceTeam, Lamp, LampStatus, PowerSource
)
from app.utils.security import get_password_hash


def init_database():
    if os.path.exists('./smart_lamp.db'):
        os.remove('./smart_lamp.db')
        print("旧数据库文件已删除")
    Base.metadata.create_all(bind=engine)
    print("数据库表已创建")
    
    db = SessionLocal()
    try:
        create_test_data(db)
        print("测试数据已插入")
    finally:
        db.close()


def create_test_data(db: Session):
    admin = User(
        username="admin",
        email="admin@smartlamp.com",
        hashed_password=get_password_hash("admin123"),
        full_name="系统管理员",
        phone="13800000000",
        role=UserRole.ADMIN,
        is_active=True
    )
    db.add(admin)

    supervisor = User(
        username="supervisor",
        email="supervisor@smartlamp.com",
        hashed_password=get_password_hash("super123"),
        full_name="运维主管",
        phone="13800000001",
        role=UserRole.SUPERVISOR,
        is_active=True
    )
    db.add(supervisor)

    municipal = User(
        username="municipal",
        email="municipal@smartlamp.com",
        hashed_password=get_password_hash("muni123"),
        full_name="市政管理员",
        phone="13800000002",
        role=UserRole.MUNICIPAL,
        is_active=True
    )
    db.add(municipal)

    db.flush()

    area1 = Area(
        name="浦东新区",
        code="SH-PD-001",
        city="上海市",
        district="浦东新区",
        description="浦东新区核心区域"
    )
    area2 = Area(
        name="黄浦区",
        code="SH-HP-001",
        city="上海市",
        district="黄浦区",
        description="黄浦区核心区域"
    )
    db.add_all([area1, area2])
    db.flush()

    team1 = MaintenanceTeam(
        name="浦东维修一队",
        area_id=area1.id,
        supervisor_id=supervisor.id,
        phone="13800000101"
    )
    team2 = MaintenanceTeam(
        name="浦东维修二队",
        area_id=area1.id,
        supervisor_id=supervisor.id,
        phone="13800000102"
    )
    team3 = MaintenanceTeam(
        name="黄浦维修队",
        area_id=area2.id,
        supervisor_id=supervisor.id,
        phone="13800000103"
    )
    db.add_all([team1, team2, team3])
    db.flush()

    worker1 = User(
        username="worker1",
        email="worker1@smartlamp.com",
        hashed_password=get_password_hash("worker123"),
        full_name="维修员张三",
        phone="13800000201",
        role=UserRole.MAINTENANCE,
        team_id=team1.id,
        is_active=True
    )
    worker2 = User(
        username="worker2",
        email="worker2@smartlamp.com",
        hashed_password=get_password_hash("worker123"),
        full_name="维修员李四",
        phone="13800000202",
        role=UserRole.MAINTENANCE,
        team_id=team1.id,
        is_active=True
    )
    worker3 = User(
        username="worker3",
        email="worker3@smartlamp.com",
        hashed_password=get_password_hash("worker123"),
        full_name="维修员王五",
        phone="13800000203",
        role=UserRole.MAINTENANCE,
        team_id=team3.id,
        is_active=True
    )
    db.add_all([worker1, worker2, worker3])
    db.flush()

    model1 = LampModel(
        name="LED-100W-001",
        brand="Philips",
        power_watts=100,
        rated_voltage=220,
        rated_current=0.45,
        lifespan_hours=50000,
        description="100W LED路灯，高效节能"
    )
    model2 = LampModel(
        name="LED-150W-001",
        brand="Philips",
        power_watts=150,
        rated_voltage=220,
        rated_current=0.68,
        lifespan_hours=50000,
        description="150W LED路灯，主干道照明"
    )
    model3 = LampModel(
        name="LED-200W-001",
        brand="OSRAM",
        power_watts=200,
        rated_voltage=220,
        rated_current=0.91,
        lifespan_hours=60000,
        description="200W LED路灯，高速公路照明"
    )
    db.add_all([model1, model2, model3])
    db.flush()

    inv1 = Inventory(
        lamp_model_id=model1.id,
        quantity=50,
        minimum_stock=10,
        location="浦东仓库A-01",
        batch_no="BATCH-2024-001"
    )
    inv2 = Inventory(
        lamp_model_id=model2.id,
        quantity=30,
        minimum_stock=10,
        location="浦东仓库A-02",
        batch_no="BATCH-2024-002"
    )
    inv3 = Inventory(
        lamp_model_id=model3.id,
        quantity=5,
        minimum_stock=10,
        location="黄浦仓库B-01",
        batch_no="BATCH-2024-003"
    )
    db.add_all([inv1, inv2, inv3])

    base_lat = 31.2304
    base_lon = 121.4737
    
    lamps = []
    for i in range(1, 11):
        lamp = Lamp(
            serial_number=f"PD-{i:04d}",
            area_id=area1.id,
            model_id=model1.id if i <= 6 else model2.id,
            latitude=base_lat + (i * 0.001),
            longitude=base_lon + (i * 0.0015),
            address=f"浦东新区世纪大道{i}号",
            status=LampStatus.NORMAL,
            brightness=100,
            power_source=PowerSource.HYBRID,
            solar_battery_level=85.5 if i % 3 != 0 else 18.0,
            total_operating_hours=45000 + (i * 500),
            installation_date=datetime(2020, 1, 1)
        )
        lamps.append(lamp)
    
    for i in range(1, 6):
        lamp = Lamp(
            serial_number=f"HP-{i:04d}",
            area_id=area2.id,
            model_id=model3.id,
            latitude=base_lat + 0.05 + (i * 0.001),
            longitude=base_lon - 0.02 + (i * 0.001),
            address=f"黄浦区南京东路{i}号",
            status=LampStatus.NORMAL,
            brightness=100,
            power_source=PowerSource.HYBRID,
            solar_battery_level=92.0,
            total_operating_hours=10000 + (i * 1000),
            installation_date=datetime(2023, 6, 1)
        )
        lamps.append(lamp)
    
    db.add_all(lamps)

    db.commit()
    print("测试数据创建完成！")
    print("=" * 50)
    print("初始化数据统计：")
    print(f"  用户账号: 6 个（4种角色）")
    print(f"  区域: 2 个")
    print(f"  维修队: 3 个")
    print(f"  灯具型号: 3 种")
    print(f"  路灯: 15 盏")
    print(f"  库存记录: 3 条")
    print("=" * 50)
    print("默认测试账号（共6个，密码均为 worker123 对于维修员，其他见下）：")
    print("  [系统管理员] admin / admin123")
    print("  [运维主管] supervisor / super123")
    print("  [市政管理员] municipal / muni123")
    print("  [维修员-浦东一队] worker1 / worker123")
    print("  [维修员-浦东一队] worker2 / worker123")
    print("  [维修员-黄浦队] worker3 / worker123")
    print("=" * 50)


if __name__ == "__main__":
    init_database()
