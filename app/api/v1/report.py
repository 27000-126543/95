from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from io import BytesIO
from urllib.parse import quote
from app.database import get_db
from app.models.models import User, UserRole, EnergyReport
from app.schemas.schemas import EnergyReportResponse
from app.utils.security import get_current_user, require_roles
from app.services.report_service import (
    generate_daily_report, generate_all_areas_daily_report,
    export_reports, get_reports, get_energy_trend, get_schedule_recommendations
)
from app.schemas.schemas import EnergyTrendResponse, ScheduleRecommendationResponse

router = APIRouter(prefix="/reports", tags=["能耗报表"])


@router.get("", response_model=List[EnergyReportResponse])
def list_reports(
    area_id: Optional[int] = None,
    model_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    return get_reports(db, area_id, model_id, start_date, end_date, skip, limit)


@router.post("/generate", response_model=List[EnergyReportResponse])
async def generate_reports(
    area_id: Optional[int] = None,
    report_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL))
):
    if area_id:
        return await generate_daily_report(db, area_id, report_date)
    else:
        return await generate_all_areas_daily_report(db)


@router.get("/export")
async def export_report_data(
    area_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    lamp_type: Optional[str] = None,
    format: str = Query("excel", enum=["excel", "csv"]),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    try:
        data = await export_reports(db, area_id, start_date, end_date, lamp_type, format)
        
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        if format == "excel":
            media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = f"能耗报表_{timestamp}.xlsx"
        else:
            media_type = "text/csv"
            filename = f"能耗报表_{timestamp}.csv"
        
        encoded_filename = quote(filename)
        return StreamingResponse(
            BytesIO(data),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/trend", response_model=EnergyTrendResponse)
def get_energy_trend_data(
    granularity: str = Query("day", enum=["day", "week", "month"]),
    area_id: Optional[int] = None,
    model_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    lamp_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    return get_energy_trend(db, granularity, area_id, model_id, start_date, end_date, lamp_type)


@router.get("/schedule-recommendations", response_model=ScheduleRecommendationResponse)
def get_schedule_suggestions(
    analysis_days: int = Query(7, ge=1, le=30),
    area_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    return get_schedule_recommendations(db, analysis_days, area_id)


@router.get("/{report_id}", response_model=EnergyReportResponse)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MUNICIPAL, UserRole.SUPERVISOR))
):
    report = db.query(EnergyReport).filter(EnergyReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="报表不存在")
    return report
