from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os

from app.database import engine, Base
from app.api.v1.auth import router as auth_router
from app.api.v1.lamp import router as lamp_router
from app.api.v1.work_order import router as work_order_router
from app.api.v1.report import router as report_router
from app.api.v1.replacement import router as replacement_router
from app.api.v1.master_data import router as master_data_router
from app.api.v1.websocket import router as websocket_router
from app.api.v1.strategy import router as strategy_router
from app.scheduler.tasks import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    print("数据库表已创建")
    
    if os.getenv("DISABLE_SCHEDULER") != "true":
        start_scheduler()
    
    yield
    
    stop_scheduler()
    print("应用已关闭")


app = FastAPI(
    title="城市智慧路灯照明与节能调度系统API",
    description="""
    城市智慧路灯照明与节能调度系统后端API

    **核心功能模块：**
    - 路灯自动调光（光照传感器+时段控制+远程手动）
    - 故障工单系统（异常检测+自动分配+超时升级）
    - 行人/车辆感应增亮
    - 灯具寿命管理和更换任务
    - 太阳能电池板电量管理和市电切换
    - 能耗报表生成和导出
    - WebSocket实时数据推送

    **API接口列表：**

    *认证接口* `/api/v1/auth/*`
    - `POST /api/v1/auth/login` - 用户登录
    - `GET  /api/v1/auth/me` - 获取当前用户信息

    *路灯管理* `/api/v1/lamps/*`
    - `GET    /api/v1/lamps` - 获取路灯列表
    - `POST   /api/v1/lamps` - 新增路灯
    - `GET    /api/v1/lamps/{id}` - 获取路灯详情
    - `PUT    /api/v1/lamps/{id}` - 更新路灯
    - `DELETE /api/v1/lamps/{id}` - 删除路灯
    - `POST   /api/v1/lamps/sensor-data` - 上传传感器数据
    - `POST   /api/v1/lamps/{id}/manual-dimming` - 手动调光
    - `POST   /api/v1/lamps/{id}/auto-mode` - 切换自动模式
    - `POST   /api/v1/lamps/{id}/trigger` - 感应触发增亮

    *故障工单* `/api/v1/work-orders/*`
    - `GET  /api/v1/work-orders` - 获取工单列表
    - `POST /api/v1/work-orders` - 创建工单
    - `POST /api/v1/work-orders/{id}/accept` - 接单
    - `PUT  /api/v1/work-orders/{id}` - 更新工单状态

    *能耗报表* `/api/v1/reports/*`
    - `GET  /api/v1/reports` - 获取报表列表（支持area_id、model_id、日期范围筛选）
    - `POST /api/v1/reports/generate` - 生成日报表
    - `GET  /api/v1/reports/export` - 导出报表（支持lamp_type、area_id、日期范围筛选，格式：excel/csv）
    - `GET  /api/v1/reports/trend` - 能耗趋势分析（按日/周/月汇总，支持多条件筛选，可直接用于图表展示）
    - `GET  /api/v1/reports/schedule-recommendations` - 调度建议分析（根据光照、触发、故障数据生成亮度策略建议）

    *调光策略* `/api/v1/strategies/*`
    - `GET    /api/v1/strategies` - 获取策略列表（支持按状态、区域筛选）
    - `POST   /api/v1/strategies` - 创建策略草稿
    - `GET    /api/v1/strategies/{id}` - 获取策略详情（可包含执行记录）
    - `PUT    /api/v1/strategies/{id}` - 修改策略草稿
    - `POST   /api/v1/strategies/{id}/approve` - 主管审批通过策略
    - `POST   /api/v1/strategies/{id}/reject` - 主管拒绝策略
    - `POST   /api/v1/strategies/{id}/execute` - 批量下发策略到指定区域/型号的路灯
    - `DELETE /api/v1/strategies/{id}` - 删除策略草稿
    - `GET    /api/v1/strategies/{id}/executions` - 查看策略执行结果（每盏灯的原亮度、新亮度、执行时间）

    *更换任务* `/api/v1/replacement/*`
    - `GET  /api/v1/replacement/tasks` - 获取更换任务列表
    - `POST /api/v1/replacement/tasks/{id}` - 更新任务状态

    *基础数据* `/api/v1/master/*`
    - `GET /api/v1/master/areas` - 获取区域列表
    - `GET /api/v1/master/lamp-models` - 获取灯具型号列表
    - `GET /api/v1/master/teams` - 获取维修队列表
    - `GET /api/v1/master/inventory` - 获取库存列表
    - `GET /api/v1/master/users` - 获取用户列表
    - `GET /api/v1/master/notifications` - 获取当前用户通知列表
    - `PUT /api/v1/master/notifications/{id}/read` - 标记单条通知已读
    - `PUT /api/v1/master/notifications/read-all` - 标记所有通知已读

    *WebSocket实时推送*
    - `WS /api/v1/ws` - WebSocket连接，实时接收调光指令、故障告警、能耗数据、策略执行等

    **默认测试账号（共6个，执行scripts/init_db.py初始化）：**
    - admin / admin123  (系统管理员)
    - supervisor / super123  (运维主管)
    - municipal / muni123  (市政管理员)
    - worker1 / worker123  (维修员-浦东一队)
    - worker2 / worker123  (维修员-浦东一队)
    - worker3 / worker123  (维修员-黄浦队)
    """,
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(lamp_router, prefix="/api/v1")
app.include_router(work_order_router, prefix="/api/v1")
app.include_router(report_router, prefix="/api/v1")
app.include_router(replacement_router, prefix="/api/v1")
app.include_router(master_data_router, prefix="/api/v1")
app.include_router(websocket_router, prefix="/api/v1")
app.include_router(strategy_router, prefix="/api/v1")


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "message": "城市智慧路灯照明与节能调度系统运行正常"
    }


@app.get("/")
async def root():
    return {
        "name": "城市智慧路灯照明与节能调度系统API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
