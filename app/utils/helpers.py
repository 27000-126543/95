from datetime import datetime, timedelta
import math
import uuid
from app.config import settings


def is_midnight_hours() -> bool:
    now = datetime.utcnow() + timedelta(hours=8)
    hour = now.hour
    return settings.MIDNIGHT_START <= hour < settings.MIDNIGHT_END


def calculate_auto_brightness(light_intensity: float) -> int:
    if is_midnight_hours():
        return settings.LOW_BRIGHTNESS
    
    if light_intensity <= settings.LOW_LUX_THRESHOLD:
        return settings.NORMAL_BRIGHTNESS
    elif light_intensity >= settings.HIGH_LUX_THRESHOLD:
        return 10
    else:
        ratio = (settings.HIGH_LUX_THRESHOLD - light_intensity) / (settings.HIGH_LUX_THRESHOLD - settings.LOW_LUX_THRESHOLD)
        return max(10, min(100, int(ratio * 100)))


def generate_order_no() -> str:
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    unique = str(uuid.uuid4().hex)[:6].upper()
    return f"WO{timestamp}{unique}"


def calculate_energy_consumed(power_watts: float, duration_seconds: int) -> float:
    return (power_watts * duration_seconds) / 3600 / 1000


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    
    a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    return R * c


def check_voltage_anomaly(voltage: float, rated_voltage: float) -> tuple:
    high_threshold = rated_voltage * 1.15
    low_threshold = rated_voltage * 0.85
    
    if voltage > high_threshold:
        return True, "over_voltage"
    elif voltage < low_threshold:
        return True, "under_voltage"
    return False, None


def check_current_anomaly(current: float, rated_current: float) -> tuple:
    over_threshold = rated_current * 1.2
    if current > over_threshold:
        return True, "over_current"
    if current <= 0:
        return True, "no_power"
    return False, None


def get_shanghai_time() -> datetime:
    return datetime.utcnow() + timedelta(hours=8)
