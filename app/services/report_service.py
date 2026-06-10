from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from io import BytesIO, StringIO
import csv
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from app.models.models import (
    Area, Lamp, EnergyRecord, EnergyReport,
    WorkOrder, WorkOrderStatus, TriggerRecord,
    LampModel, PowerSource, LampStatus, SensorData
)
from app.config import settings
from app.websocket.manager import manager


def _calculate_report_stats(
    db: Session,
    lamps: List[Lamp],
    report_date: datetime,
    end_date: datetime
) -> Dict[str, Any]:
    lamp_ids = [lamp.id for lamp in lamps]
    if not lamp_ids:
        return {
            "total_energy": 0,
            "solar_energy": 0,
            "avg_brightness": 0,
            "peak_power": 0,
            "baseline_energy": 0,
            "fault_count": 0,
            "fault_rate": 0,
            "trigger_count": 0,
            "lamp_count": 0
        }

    energy_records = db.query(EnergyRecord).filter(
        EnergyRecord.lamp_id.in_(lamp_ids),
        EnergyRecord.timestamp >= report_date,
        EnergyRecord.timestamp < end_date
    ).all()

    total_energy = sum(er.power_consumed for er in energy_records)
    solar_energy = sum(er.solar_energy_used for er in energy_records)
    avg_brightness = sum(er.brightness for er in energy_records) / len(energy_records) if energy_records else 0
    peak_power = max((er.power_consumed * 2 for er in energy_records), default=0)

    baseline_energy = 0
    for lamp in lamps:
        lamp_model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
        if lamp_model:
            baseline_energy += lamp_model.power_watts * 24 / 1000

    fault_orders = db.query(WorkOrder).filter(
        WorkOrder.lamp_id.in_(lamp_ids),
        WorkOrder.created_at >= report_date,
        WorkOrder.created_at < end_date
    ).all()

    fault_count = len(fault_orders)
    fault_rate = (fault_count / len(lamps) * 100) if lamps else 0

    trigger_count = db.query(TriggerRecord).filter(
        TriggerRecord.lamp_id.in_(lamp_ids),
        TriggerRecord.trigger_time >= report_date,
        TriggerRecord.trigger_time < end_date
    ).count()

    return {
        "total_energy": total_energy,
        "solar_energy": solar_energy,
        "avg_brightness": avg_brightness,
        "peak_power": peak_power,
        "baseline_energy": baseline_energy,
        "fault_count": fault_count,
        "fault_rate": fault_rate,
        "trigger_count": trigger_count,
        "lamp_count": len(lamps)
    }


async def generate_daily_report(db: Session, area_id: int, report_date: Optional[datetime] = None) -> List[EnergyReport]:
    if not report_date:
        report_date = (datetime.utcnow() - timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

    end_date = report_date + timedelta(days=1)

    area = db.query(Area).filter(Area.id == area_id).first()
    if not area:
        raise ValueError(f"区域ID {area_id} 不存在")

    lamps_in_area = db.query(Lamp).filter(Lamp.area_id == area_id).all()
    
    reports = []
    
    model_groups = {}
    for lamp in lamps_in_area:
        if lamp.model_id not in model_groups:
            model_groups[lamp.model_id] = []
        model_groups[lamp.model_id].append(lamp)
    
    for model_id, model_lamps in model_groups.items():
        stats = _calculate_report_stats(db, model_lamps, report_date, end_date)
        energy_saved = max(0, stats["baseline_energy"] - stats["total_energy"])
        energy_saving_rate = (energy_saved / stats["baseline_energy"] * 100) if stats["baseline_energy"] > 0 else 0
        
        report = EnergyReport(
            area_id=area_id,
            model_id=model_id,
            report_date=report_date,
            total_energy_consumed=round(stats["total_energy"], 2),
            solar_energy_contribution=round(stats["solar_energy"], 2),
            energy_saved=round(energy_saved, 2),
            energy_saving_rate=round(energy_saving_rate, 2),
            fault_count=stats["fault_count"],
            fault_rate=round(stats["fault_rate"], 2),
            lamp_count=stats["lamp_count"],
            avg_brightness=round(stats["avg_brightness"], 2),
            trigger_count=stats["trigger_count"],
            peak_power=round(stats["peak_power"], 2),
            created_at=datetime.utcnow()
        )
        db.add(report)
        reports.append(report)
    
    all_stats = _calculate_report_stats(db, lamps_in_area, report_date, end_date)
    energy_saved = max(0, all_stats["baseline_energy"] - all_stats["total_energy"])
    energy_saving_rate = (energy_saved / all_stats["baseline_energy"] * 100) if all_stats["baseline_energy"] > 0 else 0
    
    total_report = EnergyReport(
        area_id=area_id,
        model_id=None,
        report_date=report_date,
        total_energy_consumed=round(all_stats["total_energy"], 2),
        solar_energy_contribution=round(all_stats["solar_energy"], 2),
        energy_saved=round(energy_saved, 2),
        energy_saving_rate=round(energy_saving_rate, 2),
        fault_count=all_stats["fault_count"],
        fault_rate=round(all_stats["fault_rate"], 2),
        lamp_count=all_stats["lamp_count"],
        avg_brightness=round(all_stats["avg_brightness"], 2),
        trigger_count=all_stats["trigger_count"],
        peak_power=round(all_stats["peak_power"], 2),
        created_at=datetime.utcnow()
    )
    db.add(total_report)
    reports.append(total_report)
    
    db.commit()
    
    for report in reports:
        db.refresh(report)
        lamp_model = db.query(LampModel).filter(LampModel.id == report.model_id).first() if report.model_id else None
        
        await manager.broadcast_energy_data({
            "report_id": report.id,
            "area_id": area_id,
            "area_name": area.name,
            "model_id": report.model_id,
            "model_name": lamp_model.name if lamp_model else "全部型号",
            "report_date": report_date.isoformat(),
            "total_energy_consumed": report.total_energy_consumed,
            "solar_energy_contribution": report.solar_energy_contribution,
            "energy_saved": report.energy_saved,
            "energy_saving_rate": report.energy_saving_rate,
            "fault_count": report.fault_count,
            "fault_rate": report.fault_rate,
            "lamp_count": report.lamp_count,
            "avg_brightness": report.avg_brightness,
            "trigger_count": report.trigger_count,
            "peak_power": report.peak_power,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    return reports


async def generate_all_areas_daily_report(db: Session) -> List[EnergyReport]:
    areas = db.query(Area).all()
    reports = []
    for area in areas:
        area_reports = await generate_daily_report(db, area.id)
        reports.extend(area_reports)
    return reports


async def export_reports(
    db: Session,
    area_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    lamp_type: Optional[str] = None,
    format: str = "excel"
) -> bytes:
    lamps_query = db.query(Lamp)
    
    if area_id:
        lamps_query = lamps_query.filter(Lamp.area_id == area_id)
    
    if lamp_type:
        try:
            model_id = int(lamp_type)
            model_exists = db.query(LampModel).filter(LampModel.id == model_id).first()
            if model_exists:
                lamps_query = lamps_query.filter(Lamp.model_id == model_id)
            else:
                lamp_models = db.query(LampModel).filter(
                    (LampModel.name.like(f"%{lamp_type}%")) |
                    (LampModel.brand.like(f"%{lamp_type}%")) |
                    (LampModel.description.like(f"%{lamp_type}%"))
                ).all()
                if lamp_models:
                    model_ids = [m.id for m in lamp_models]
                    lamps_query = lamps_query.filter(Lamp.model_id.in_(model_ids))
        except ValueError:
            lamp_models = db.query(LampModel).filter(
                (LampModel.name.like(f"%{lamp_type}%")) |
                (LampModel.brand.like(f"%{lamp_type}%")) |
                (LampModel.description.like(f"%{lamp_type}%"))
            ).all()
            if lamp_models:
                model_ids = [m.id for m in lamp_models]
                lamps_query = lamps_query.filter(Lamp.model_id.in_(model_ids))
    
    lamps = lamps_query.all()
    lamp_ids = [lamp.id for lamp in lamps]
    
    if not lamp_ids:
        data = []
    else:
        if not start_date:
            start_date = (datetime.utcnow() - timedelta(days=30)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        if not end_date:
            end_date = (datetime.utcnow() + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        
        energy_records = db.query(EnergyRecord).filter(
            EnergyRecord.lamp_id.in_(lamp_ids),
            EnergyRecord.timestamp >= start_date,
            EnergyRecord.timestamp < end_date
        ).all()
        
        lamp_model_map = {}
        for lamp in lamps:
            lamp_model_map[lamp.id] = lamp.model_id
        
        daily_model_stats = {}
        for er in energy_records:
            date_key = er.timestamp.strftime("%Y-%m-%d")
            model_id = lamp_model_map.get(er.lamp_id)
            key = (date_key, model_id)
            if key not in daily_model_stats:
                daily_model_stats[key] = {
                    "total_energy": 0,
                    "solar_energy": 0,
                    "brightness_sum": 0,
                    "count": 0,
                    "peak_power": 0
                }
            daily_model_stats[key]["total_energy"] += er.power_consumed
            daily_model_stats[key]["solar_energy"] += er.solar_energy_used
            daily_model_stats[key]["brightness_sum"] += er.brightness
            daily_model_stats[key]["count"] += 1
            daily_model_stats[key]["peak_power"] = max(
                daily_model_stats[key]["peak_power"],
                er.power_consumed * 2
            )
        
        fault_orders = db.query(WorkOrder).filter(
            WorkOrder.lamp_id.in_(lamp_ids),
            WorkOrder.created_at >= start_date,
            WorkOrder.created_at < end_date
        ).all()
        
        daily_model_faults = {}
        for fo in fault_orders:
            date_key = fo.created_at.strftime("%Y-%m-%d")
            model_id = lamp_model_map.get(fo.lamp_id)
            key = (date_key, model_id)
            daily_model_faults[key] = daily_model_faults.get(key, 0) + 1
        
        triggers = db.query(TriggerRecord).filter(
            TriggerRecord.lamp_id.in_(lamp_ids),
            TriggerRecord.trigger_time >= start_date,
            TriggerRecord.trigger_time < end_date
        ).all()
        
        daily_model_triggers = {}
        for tr in triggers:
            date_key = tr.trigger_time.strftime("%Y-%m-%d")
            model_id = lamp_model_map.get(tr.lamp_id)
            key = (date_key, model_id)
            daily_model_triggers[key] = daily_model_triggers.get(key, 0) + 1
        
        model_baseline = {}
        model_lamp_count = {}
        for lamp in lamps:
            if lamp.model_id not in model_baseline:
                model_obj = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
                model_baseline[lamp.model_id] = model_obj.power_watts * 24 / 1000 if model_obj else 0
                model_lamp_count[lamp.model_id] = 0
            model_lamp_count[lamp.model_id] += 1
        
        area_map = {}
        model_map = {}
        for lamp in lamps:
            if lamp.area_id not in area_map:
                area = db.query(Area).filter(Area.id == lamp.area_id).first()
                area_map[lamp.area_id] = area.name if area else "未知"
            if lamp.model_id not in model_map:
                model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
                model_map[lamp.model_id] = model.name if model else "未知"
        
        area_name = area_map.get(area_id, "全部区域") if area_id else "全部区域"
        
        all_keys = sorted(daily_model_stats.keys(), key=lambda x: (x[0], x[1] if x[1] is not None else 0))
        
        data = []
        for (date_key, model_id) in all_keys:
            stats = daily_model_stats[(date_key, model_id)]
            lamp_count = model_lamp_count.get(model_id, 0)
            total_energy = stats["total_energy"]
            avg_brightness = stats["brightness_sum"] / stats["count"] if stats["count"] > 0 else 0
            fault_count = daily_model_faults.get((date_key, model_id), 0)
            fault_rate = (fault_count / lamp_count * 100) if lamp_count else 0
            trigger_count = daily_model_triggers.get((date_key, model_id), 0)
            baseline_energy = model_baseline.get(model_id, 0) * lamp_count
            energy_saved = max(0, baseline_energy - total_energy)
            energy_saving_rate = (energy_saved / baseline_energy * 100) if baseline_energy > 0 else 0
            
            data.append({
                "区域": area_name,
                "灯具型号": model_map.get(model_id, "未知型号"),
                "统计日期": date_key,
                "路灯数量": lamp_count,
                "总用电量(kWh)": round(total_energy, 2),
                "太阳能贡献(kWh)": round(stats["solar_energy"], 2),
                "节能量(kWh)": round(energy_saved, 2),
                "节能率(%)": round(energy_saving_rate, 2),
                "故障数量": fault_count,
                "故障率(%)": round(fault_rate, 2),
                "平均亮度(%)": round(avg_brightness, 2),
                "感应触发次数": trigger_count,
                "峰值功率(kW)": round(stats["peak_power"], 2)
            })
    
    if format == "excel":
        output = BytesIO()
        wb = Workbook()
        ws = wb.active
        ws.title = "能耗报表"
        
        headers = list(data[0].keys()) if data else [
            "区域", "灯具型号", "统计日期", "路灯数量", "总用电量(kWh)",
            "太阳能贡献(kWh)", "节能量(kWh)", "节能率(%)", "故障数量",
            "故障率(%)", "平均亮度(%)", "感应触发次数", "峰值功率(kW)"
        ]
        ws.append(headers)
        
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='center')
        
        for row in data:
            ws.append(list(row.values()))
        
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(output)
        output.seek(0)
        return output.getvalue()
    elif format == "csv":
        output = StringIO()
        writer = csv.writer(output)
        
        if data:
            writer.writerow(data[0].keys())
            for row in data:
                writer.writerow(row.values())
        else:
            writer.writerow([
                "区域", "灯具型号", "统计日期", "路灯数量", "总用电量(kWh)",
                "太阳能贡献(kWh)", "节能量(kWh)", "节能率(%)", "故障数量",
                "故障率(%)", "平均亮度(%)", "感应触发次数", "峰值功率(kW)"
            ])
        
        return output.getvalue().encode("utf-8-sig")
    else:
        raise ValueError(f"不支持的导出格式: {format}")


def get_reports(
    db: Session,
    area_id: Optional[int] = None,
    model_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 100
) -> List[EnergyReport]:
    query = db.query(EnergyReport)
    
    if area_id:
        query = query.filter(EnergyReport.area_id == area_id)
    if model_id is not None:
        query = query.filter(EnergyReport.model_id == model_id)
    if start_date:
        query = query.filter(EnergyReport.report_date >= start_date)
    if end_date:
        query = query.filter(EnergyReport.report_date <= end_date)
    
    return query.order_by(EnergyReport.report_date.desc()).offset(skip).limit(limit).all()


def get_energy_trend(
    db: Session,
    granularity: str = "day",
    area_id: Optional[int] = None,
    model_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    lamp_type: Optional[str] = None
) -> Dict[str, Any]:
    lamps_query = db.query(Lamp)
    
    if area_id:
        lamps_query = lamps_query.filter(Lamp.area_id == area_id)
    
    if lamp_type:
        try:
            mid = int(lamp_type)
            model_exists = db.query(LampModel).filter(LampModel.id == mid).first()
            if model_exists:
                lamps_query = lamps_query.filter(Lamp.model_id == mid)
            else:
                lamp_models = db.query(LampModel).filter(
                    (LampModel.name.like(f"%{lamp_type}%")) |
                    (LampModel.brand.like(f"%{lamp_type}%")) |
                    (LampModel.description.like(f"%{lamp_type}%"))
                ).all()
                if lamp_models:
                    model_ids = [m.id for m in lamp_models]
                    lamps_query = lamps_query.filter(Lamp.model_id.in_(model_ids))
        except ValueError:
            lamp_models = db.query(LampModel).filter(
                (LampModel.name.like(f"%{lamp_type}%")) |
                (LampModel.brand.like(f"%{lamp_type}%")) |
                (LampModel.description.like(f"%{lamp_type}%"))
            ).all()
            if lamp_models:
                model_ids = [m.id for m in lamp_models]
                lamps_query = lamps_query.filter(Lamp.model_id.in_(model_ids))
    
    if model_id is not None:
        lamps_query = lamps_query.filter(Lamp.model_id == model_id)
    
    lamps = lamps_query.all()
    lamp_ids = [lamp.id for lamp in lamps]
    
    if not lamp_ids:
        return {
            "granularity": granularity,
            "start_date": start_date,
            "end_date": end_date,
            "data": [],
            "summary": {
                "total_energy": 0,
                "solar_ratio": 0,
                "avg_saving_rate": 0,
                "total_faults": 0,
                "total_triggers": 0
            }
        }
    
    if not start_date:
        if granularity == "day":
            start_date = (datetime.utcnow() - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        elif granularity == "week":
            start_date = (datetime.utcnow() - timedelta(weeks=4)).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            start_date = (datetime.utcnow() - timedelta(days=90)).replace(hour=0, minute=0, second=0, microsecond=0)
    if not end_date:
        end_date = (datetime.utcnow() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    
    energy_records = db.query(EnergyRecord).filter(
        EnergyRecord.lamp_id.in_(lamp_ids),
        EnergyRecord.timestamp >= start_date,
        EnergyRecord.timestamp < end_date
    ).order_by(EnergyRecord.timestamp).all()
    
    lamp_model_map = {}
    area_map = {}
    model_map = {}
    model_baseline = {}
    model_lamp_count = {}
    
    for lamp in lamps:
        lamp_model_map[lamp.id] = lamp.model_id
        if lamp.area_id not in area_map:
            area = db.query(Area).filter(Area.id == lamp.area_id).first()
            area_map[lamp.area_id] = area.name if area else "未知"
        if lamp.model_id not in model_map:
            model = db.query(LampModel).filter(LampModel.id == lamp.model_id).first()
            model_map[lamp.model_id] = model.name if model else "未知"
            model_baseline[lamp.model_id] = model.power_watts if model else 100
            model_lamp_count[lamp.model_id] = 0
        model_lamp_count[lamp.model_id] += 1
    
    grouped_data = {}
    for er in energy_records:
        ts = er.timestamp
        model_id = lamp_model_map.get(er.lamp_id)
        
        if granularity == "day":
            period_key = ts.strftime("%Y-%m-%d")
            period_start = ts.replace(hour=0, minute=0, second=0, microsecond=0)
            period_end = period_start + timedelta(days=1)
        elif granularity == "week":
            week_start = ts - timedelta(days=ts.weekday())
            period_key = week_start.strftime("%Y-W%W")
            period_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
            period_end = period_start + timedelta(weeks=1)
        else:
            period_key = ts.strftime("%Y-%m")
            period_start = ts.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if period_start.month == 12:
                period_end = period_start.replace(year=period_start.year + 1, month=1)
            else:
                period_end = period_start.replace(month=period_start.month + 1)
        
        key = (period_key, model_id)
        if key not in grouped_data:
            grouped_data[key] = {
                "period": period_key,
                "period_start": period_start,
                "period_end": period_end,
                "total_energy": 0,
                "solar_energy": 0,
                "brightness_sum": 0,
                "count": 0,
                "model_id": model_id,
                "area_id": area_id
            }
        grouped_data[key]["total_energy"] += er.power_consumed
        grouped_data[key]["solar_energy"] += er.solar_energy_used
        grouped_data[key]["brightness_sum"] += er.brightness
        grouped_data[key]["count"] += 1
    
    fault_orders = db.query(WorkOrder).filter(
        WorkOrder.lamp_id.in_(lamp_ids),
        WorkOrder.created_at >= start_date,
        WorkOrder.created_at < end_date
    ).all()
    
    daily_faults = {}
    for fo in fault_orders:
        ts = fo.created_at
        if granularity == "day":
            period_key = ts.strftime("%Y-%m-%d")
        elif granularity == "week":
            week_start = ts - timedelta(days=ts.weekday())
            period_key = week_start.strftime("%Y-W%W")
        else:
            period_key = ts.strftime("%Y-%m")
        model_id = lamp_model_map.get(fo.lamp_id)
        key = (period_key, model_id)
        daily_faults[key] = daily_faults.get(key, 0) + 1
    
    triggers = db.query(TriggerRecord).filter(
        TriggerRecord.lamp_id.in_(lamp_ids),
        TriggerRecord.trigger_time >= start_date,
        TriggerRecord.trigger_time < end_date
    ).all()
    
    daily_triggers = {}
    for tr in triggers:
        ts = tr.trigger_time
        if granularity == "day":
            period_key = ts.strftime("%Y-%m-%d")
        elif granularity == "week":
            week_start = ts - timedelta(days=ts.weekday())
            period_key = week_start.strftime("%Y-W%W")
        else:
            period_key = ts.strftime("%Y-%m")
        model_id = lamp_model_map.get(tr.lamp_id)
        key = (period_key, model_id)
        daily_triggers[key] = daily_triggers.get(key, 0) + 1
    
    trend_data = []
    sorted_keys = sorted(grouped_data.keys(), key=lambda x: (x[0], x[1] if x[1] is not None else 0))
    
    period_sums = {}
    for (period_key, model_id) in sorted_keys:
        stats = grouped_data[(period_key, model_id)]
        lamp_count = model_lamp_count.get(model_id, 0)
        total_energy = stats["total_energy"]
        solar_energy = stats["solar_energy"]
        solar_ratio = (solar_energy / total_energy * 100) if total_energy > 0 else 0
        avg_brightness = stats["brightness_sum"] / stats["count"] if stats["count"] > 0 else 0
        fault_count = daily_faults.get((period_key, model_id), 0)
        trigger_count = daily_triggers.get((period_key, model_id), 0)
        
        baseline = model_baseline.get(model_id, 100) * lamp_count * 24 / 1000
        energy_saved = max(0, baseline - total_energy)
        energy_saving_rate = (energy_saved / baseline * 100) if baseline > 0 else 0
        
        if period_key not in period_sums:
            period_sums[period_key] = {"prev": 0, "current": 0}
        
        item = {
            "period": stats["period"],
            "period_start": stats["period_start"],
            "period_end": stats["period_end"],
            "total_energy_consumed": round(total_energy, 2),
            "solar_energy_used": round(solar_energy, 2),
            "solar_ratio": round(solar_ratio, 2),
            "energy_saved": round(energy_saved, 2),
            "energy_saving_rate": round(energy_saving_rate, 2),
            "fault_count": fault_count,
            "lamp_count": lamp_count,
            "trigger_count": trigger_count,
            "avg_brightness": round(avg_brightness, 2),
            "area_id": area_id,
            "area_name": area_map.get(area_id, "全部区域") if area_id else "全部区域",
            "model_id": model_id,
            "model_name": model_map.get(model_id, "未知型号"),
            "yoy_change": None,
            "mom_change": None
        }
        trend_data.append(item)
    
    total_energy = sum(d["total_energy_consumed"] for d in trend_data)
    total_solar = sum(d["solar_energy_used"] for d in trend_data)
    total_saved = sum(d["energy_saved"] for d in trend_data)
    total_faults = sum(d["fault_count"] for d in trend_data)
    total_triggers = sum(d["trigger_count"] for d in trend_data)
    avg_saving_rate = (total_saved / (total_energy + total_saved) * 100) if (total_energy + total_saved) > 0 else 0
    solar_ratio = (total_solar / total_energy * 100) if total_energy > 0 else 0
    
    return {
        "granularity": granularity,
        "start_date": start_date,
        "end_date": end_date,
        "data": trend_data,
        "summary": {
            "total_energy": round(total_energy, 2),
            "total_solar": round(total_solar, 2),
            "solar_ratio": round(solar_ratio, 2),
            "total_saved": round(total_saved, 2),
            "avg_saving_rate": round(avg_saving_rate, 2),
            "total_faults": total_faults,
            "total_triggers": total_triggers,
            "unique_areas": len(set(d["area_id"] for d in trend_data if d["area_id"])),
            "unique_models": len(set(d["model_id"] for d in trend_data if d["model_id"])),
            "total_lamps": len(lamps)
        }
    }


def get_schedule_recommendations(
    db: Session,
    analysis_days: int = 7,
    area_id: Optional[int] = None
) -> Dict[str, Any]:
    end_date = datetime.utcnow()
    start_date = (end_date - timedelta(days=analysis_days)).replace(hour=0, minute=0, second=0, microsecond=0)
    
    areas_query = db.query(Area)
    if area_id:
        areas_query = areas_query.filter(Area.id == area_id)
    areas = areas_query.all()
    
    if not areas:
        return {
            "analysis_period": {"start_date": start_date, "end_date": end_date, "days": analysis_days},
            "recommendations": [],
            "total_estimated_saving": 0,
            "summary": {}
        }
    
    recommendations = []
    total_saving = 0
    
    for area in areas:
        lamps_in_area = db.query(Lamp).filter(Lamp.area_id == area.id, Lamp.status == LampStatus.NORMAL).all()
        if not lamps_in_area:
            continue
        
        model_groups = {}
        for lamp in lamps_in_area:
            if lamp.model_id not in model_groups:
                model_groups[lamp.model_id] = []
            model_groups[lamp.model_id].append(lamp)
        
        for model_id, model_lamps in model_groups.items():
            lamp_ids = [l.id for l in model_lamps]
            lamp_model = db.query(LampModel).filter(LampModel.id == model_id).first()
            
            sensor_data = db.query(SensorData).filter(
                SensorData.lamp_id.in_(lamp_ids),
                SensorData.timestamp >= start_date,
                SensorData.timestamp < end_date
            ).all()
            
            total_light = sum(s.light_intensity for s in sensor_data) if sensor_data else 0
            avg_light = total_light / len(sensor_data) if sensor_data else 500
            
            triggers = db.query(TriggerRecord).filter(
                TriggerRecord.lamp_id.in_(lamp_ids),
                TriggerRecord.trigger_time >= start_date,
                TriggerRecord.trigger_time < end_date
            ).all()
            
            total_triggers = len(triggers)
            triggers_per_day = total_triggers / analysis_days if analysis_days > 0 else 0
            
            faults = db.query(WorkOrder).filter(
                WorkOrder.lamp_id.in_(lamp_ids),
                WorkOrder.created_at >= start_date,
                WorkOrder.created_at < end_date
            ).all()
            
            fault_rate = (len(faults) / len(model_lamps) * 100) if model_lamps else 0
            
            avg_brightness = sum(l.brightness for l in model_lamps) / len(model_lamps) if model_lamps else 100
            
            if triggers_per_day < 1 and fault_rate < 5 and avg_light > 300:
                recommended_brightness = 30
                priority = "high"
                reason = "该路段夜间人车稀少，光照条件良好，可大幅降低亮度"
                trigger_freq = "极低"
            elif triggers_per_day < 5 and fault_rate < 10 and avg_light > 100:
                recommended_brightness = 50
                priority = "medium"
                reason = "该路段夜间人流较少，可适当降低亮度"
                trigger_freq = "较低"
            elif triggers_per_day < 10 and fault_rate < 15:
                recommended_brightness = 70
                priority = "low"
                reason = "该路段有一定人流，建议适度降低亮度"
                trigger_freq = "中等"
            else:
                recommended_brightness = 85
                priority = "none"
                reason = "该路段夜间人车流较多，不建议过度降亮"
                trigger_freq = "较高"
            
            baseline_power = lamp_model.power_watts if lamp_model else 100
            baseline_energy = baseline_power * len(model_lamps) * 8 / 1000
            new_energy = baseline_power * recommended_brightness / 100 * len(model_lamps) * 8 / 1000
            estimated_saving = baseline_energy - new_energy
            saving_rate = (estimated_saving / baseline_energy * 100) if baseline_energy > 0 else 0
            
            total_saving += estimated_saving
            
            recommendations.append({
                "area_id": area.id,
                "area_name": area.name,
                "model_id": model_id,
                "model_name": lamp_model.name if lamp_model else "未知型号",
                "lamp_count": len(model_lamps),
                "current_avg_brightness": round(avg_brightness, 1),
                "recommended_brightness": recommended_brightness,
                "start_time": "00:00",
                "end_time": "05:00",
                "reason": reason,
                "trigger_frequency": trigger_freq,
                "fault_rate": round(fault_rate, 2),
                "avg_light_intensity": round(avg_light, 1),
                "estimated_energy_saving": round(estimated_saving, 2),
                "estimated_saving_rate": round(saving_rate, 2),
                "priority": priority
            })
    
    recommendations.sort(key=lambda x: x["estimated_energy_saving"], reverse=True)
    
    high_prio = len([r for r in recommendations if r["priority"] == "high"])
    medium_prio = len([r for r in recommendations if r["priority"] == "medium"])
    low_prio = len([r for r in recommendations if r["priority"] == "low"])
    
    return {
        "analysis_period": {
            "start_date": start_date,
            "end_date": end_date,
            "days": analysis_days
        },
        "recommendations": recommendations,
        "total_estimated_saving": round(total_saving, 2),
        "summary": {
            "total_areas": len(areas),
            "total_recommendations": len(recommendations),
            "high_priority_count": high_prio,
            "medium_priority_count": medium_prio,
            "low_priority_count": low_prio,
            "avg_potential_saving_rate": round((total_saving / (sum(r["estimated_energy_saving"] / (r["estimated_saving_rate"] / 100) if r["estimated_saving_rate"] > 0 else 0) for r in recommendations)) * 100, 2) if recommendations and total_saving > 0 else 0
        }
    }
