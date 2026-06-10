from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict, List, Set
import json
from datetime import datetime
import uuid
from app.models.models import User, UserRole


class Connection:
    def __init__(self, websocket: WebSocket, user: User, client_id: str):
        self.websocket = websocket
        self.user = user
        self.client_id = client_id
        self.connected_at = datetime.utcnow()


class WebSocketManager:
    def __init__(self):
        self.active_connections: Dict[str, Connection] = {}
        self.role_subscribers: Dict[UserRole, Set[str]] = {
            role: set() for role in UserRole
        }

    async def connect(self, websocket: WebSocket, user: User) -> str:
        await websocket.accept()
        client_id = str(uuid.uuid4())
        connection = Connection(websocket, user, client_id)
        self.active_connections[client_id] = connection
        self.role_subscribers[user.role].add(client_id)
        return client_id

    def disconnect(self, client_id: str):
        if client_id in self.active_connections:
            connection = self.active_connections[client_id]
            self.role_subscribers[connection.user.role].discard(client_id)
            del self.active_connections[client_id]

    async def send_personal_message(self, message: dict, client_id: str):
        if client_id in self.active_connections:
            try:
                message["timestamp"] = datetime.utcnow().isoformat()
                await self.active_connections[client_id].websocket.send_json(message)
            except:
                self.disconnect(client_id)

    async def send_to_user(self, message: dict, user_id: int):
        for client_id, connection in self.active_connections.items():
            if connection.user.id == user_id:
                await self.send_personal_message(message, client_id)

    async def send_to_role(self, message: dict, role: UserRole):
        client_ids = list(self.role_subscribers.get(role, set()))
        for client_id in client_ids:
            await self.send_personal_message(message, client_id)

    async def send_to_all(self, message: dict):
        client_ids = list(self.active_connections.keys())
        for client_id in client_ids:
            await self.send_personal_message(message, client_id)

    async def broadcast_dimming_command(self, dimming_data: dict):
        message = {
            "type": "dimming_command",
            "data": dimming_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)
        await self.send_to_role(message, UserRole.MUNICIPAL)

    async def broadcast_fault_alert(self, fault_data: dict):
        message = {
            "type": "fault_alert",
            "data": fault_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)
        await self.send_to_role(message, UserRole.MUNICIPAL)

    async def broadcast_energy_data(self, energy_data: dict):
        message = {
            "type": "energy_data",
            "data": energy_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)
        await self.send_to_role(message, UserRole.MUNICIPAL)

    async def broadcast_work_order_update(self, order_data: dict):
        message = {
            "type": "work_order_update",
            "data": order_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)
        await self.send_to_role(message, UserRole.MUNICIPAL)

    async def broadcast_sensor_data(self, sensor_data: dict):
        message = {
            "type": "sensor_data",
            "data": sensor_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)

    async def broadcast_trigger_event(self, trigger_data: dict):
        message = {
            "type": "trigger_event",
            "data": trigger_data
        }
        await self.send_to_role(message, UserRole.MUNICIPAL)
        await self.send_to_role(message, UserRole.SUPERVISOR)

    async def broadcast_power_source_switch(self, switch_data: dict):
        message = {
            "type": "power_source_switch",
            "data": switch_data
        }
        await self.send_to_role(message, UserRole.MAINTENANCE)
        await self.send_to_role(message, UserRole.SUPERVISOR)
        await self.send_to_role(message, UserRole.MUNICIPAL)

    def get_connected_users_count(self) -> int:
        return len(self.active_connections)

    def get_connected_roles_count(self) -> Dict[str, int]:
        return {role.value: len(clients) for role, clients in self.role_subscribers.items()}


manager = WebSocketManager()
