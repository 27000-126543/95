from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from app.database import get_db
from app.models.models import User
from app.config import settings
from app.websocket.manager import manager
import json

router = APIRouter(tags=["WebSocket实时推送"])


async def get_user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            return None
    except JWTError:
        return None
    
    user = db.query(User).filter(User.username == username).first()
    return user


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(...),
    db: Session = Depends(get_db)
):
    user = await get_user_from_token(token, db)
    if not user or not user.is_active:
        await websocket.close(code=1008, reason="认证失败")
        return

    client_id = await manager.connect(websocket, user)
    
    try:
        await manager.send_personal_message({
            "type": "connection_established",
            "data": {
                "client_id": client_id,
                "user_id": user.id,
                "role": user.role.value,
                "message": "连接已建立"
            }
        }, client_id)

        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                msg_type = message.get("type")
                
                if msg_type == "ping":
                    await manager.send_personal_message({
                        "type": "pong",
                        "timestamp": message.get("timestamp")
                    }, client_id)
                
                elif msg_type == "subscribe":
                    topics = message.get("topics", [])
                    await manager.send_personal_message({
                        "type": "subscribed",
                        "data": {"topics": topics}
                    }, client_id)
                
            except json.JSONDecodeError:
                pass
            
    except WebSocketDisconnect:
        manager.disconnect(client_id)
        print(f"客户端 {client_id} 已断开连接")
    except Exception as e:
        manager.disconnect(client_id)
        print(f"WebSocket连接异常: {e}")


@router.get("/ws/status")
async def get_websocket_status():
    return {
        "connected_users": manager.get_connected_users_count(),
        "roles": manager.get_connected_roles_count()
    }
