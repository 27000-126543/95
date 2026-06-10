from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
import asyncio
from app.database import SessionLocal
from app.services.fault_service import check_and_escalate_overdue_orders
from app.services.report_service import generate_all_areas_daily_report
from app.services.lamp_service import check_lamp_lifespan, restore_brightness_after_trigger
from app.services.power_service import monitor_solar_battery_all
from app.services.replacement_service import check_low_inventory
from app.models.models import TriggerRecord
from app.config import settings

scheduler = AsyncIOScheduler(timezone=settings.TIMEZONE)


async def run_with_db(task_func, *args, **kwargs):
    db = SessionLocal()
    try:
        return await task_func(db, *args, **kwargs)
    finally:
        db.close()


async def check_overdue_orders_task():
    print(f"[{datetime.utcnow()}] 开始检查超时工单...")
    result = await run_with_db(check_and_escalate_overdue_orders)
    print(f"[{datetime.utcnow()}] 检查完成，升级了 {len(result)} 个工单")


async def generate_daily_reports_task():
    print(f"[{datetime.utcnow()}] 开始生成每日能耗报表...")
    reports = await run_with_db(generate_all_areas_daily_report)
    print(f"[{datetime.utcnow()}] 报表生成完成，共生成 {len(reports)} 份报表")


async def check_lamp_lifespan_task():
    print(f"[{datetime.utcnow()}] 开始检查灯具寿命...")
    result = await run_with_db(check_lamp_lifespan)
    print(f"[{datetime.utcnow()}] 检查完成，发现 {len(result)} 盏灯需要更换")


async def monitor_solar_battery_task():
    print(f"[{datetime.utcnow()}] 开始监控太阳能电池电量...")
    result = await run_with_db(monitor_solar_battery_all)
    print(f"[{datetime.utcnow()}] 监控完成，切换了 {len(result)} 盏灯的电源")


async def check_low_inventory_task():
    print(f"[{datetime.utcnow()}] 开始检查库存...")
    result = await run_with_db(check_low_inventory)
    print(f"[{datetime.utcnow()}] 检查完成，发现 {len(result)} 个低库存项")


async def check_trigger_restoration_task():
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        pending_triggers = db.query(TriggerRecord).filter(
            TriggerRecord.restored_at.is_(None)
        ).all()

        for trigger in pending_triggers:
            elapsed = (now - trigger.trigger_time).total_seconds()
            if elapsed >= trigger.duration_seconds:
                await restore_brightness_after_trigger(db, trigger.id)
    finally:
        db.close()


def start_scheduler():
    scheduler.add_job(
        check_overdue_orders_task,
        IntervalTrigger(minutes=5),
        id="check_overdue_orders",
        replace_existing=True
    )

    scheduler.add_job(
        generate_daily_reports_task,
        CronTrigger(hour=0, minute=0, timezone=settings.TIMEZONE),
        id="generate_daily_reports",
        replace_existing=True
    )

    scheduler.add_job(
        check_lamp_lifespan_task,
        CronTrigger(hour=1, minute=0, timezone=settings.TIMEZONE),
        id="check_lamp_lifespan",
        replace_existing=True
    )

    scheduler.add_job(
        monitor_solar_battery_task,
        IntervalTrigger(minutes=10),
        id="monitor_solar_battery",
        replace_existing=True
    )

    scheduler.add_job(
        check_low_inventory_task,
        CronTrigger(hour=2, minute=0, timezone=settings.TIMEZONE),
        id="check_low_inventory",
        replace_existing=True
    )

    scheduler.add_job(
        check_trigger_restoration_task,
        IntervalTrigger(seconds=30),
        id="check_trigger_restoration",
        replace_existing=True
    )

    scheduler.start()
    print("调度器已启动")


def stop_scheduler():
    try:
        if scheduler.running:
            scheduler.shutdown()
        print("调度器已停止")
    except Exception as e:
        print(f"停止调度器时出错: {e}")
