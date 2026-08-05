import datetime
import time
import requests

class LocationAndTimeService:
    def __init__(self):
        self._cached_location = None
        self._last_fetch_time = 0
        self._cache_duration = 3600  # 1 hour cache

    def get_time_info(self):
        """Returns current date, day, and time details."""
        now = datetime.datetime.now()
        date_str = now.strftime("%B %d, %Y")
        day_str = now.strftime("%A")
        time_str = now.strftime("%I:%M:%S %p")
        short_time_str = now.strftime("%I:%M %p")
        
        return {
            "date": date_str,
            "day": day_str,
            "time": time_str,
            "short_time": short_time_str,
            "iso": now.isoformat(),
            "spoken_time": f"It is currently {short_time_str} on {day_str}, {date_str}."
        }

    def get_location_info(self, force_refresh=False):
        """Fetches geographic location based on public IP address."""
        current_time = time.time()
        
        if not force_refresh and self._cached_location and (current_time - self._last_fetch_time < self._cache_duration):
            return self._cached_location

        try:
            # Primary service: ip-api.com (free, reliable JSON endpoint)
            response = requests.get("http://ip-api.com/json/", timeout=4)
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "success":
                    loc_info = {
                        "city": data.get("city", "Unknown City"),
                        "region": data.get("regionName", "Unknown Region"),
                        "country": data.get("country", "Unknown Country"),
                        "ip": data.get("query", "Unknown IP"),
                        "isp": data.get("isp", "Unknown ISP"),
                        "timezone": data.get("timezone", "Unknown Timezone"),
                        "lat": data.get("lat"),
                        "lon": data.get("lon"),
                        "status": "success",
                        "spoken_location": f"You are currently located in {data.get('city')}, {data.get('regionName')}, {data.get('country')}."
                    }
                    self._cached_location = loc_info
                    self._last_fetch_time = current_time
                    return loc_info
        except Exception:
            pass

        # Fallback service: ipapi.co
        try:
            response = requests.get("https://ipapi.co/json/", timeout=4)
            if response.status_code == 200:
                data = response.json()
                loc_info = {
                    "city": data.get("city", "Unknown City"),
                    "region": data.get("region", "Unknown Region"),
                    "country": data.get("country_name", "Unknown Country"),
                    "ip": data.get("ip", "Unknown IP"),
                    "isp": data.get("org", "Unknown ISP"),
                    "timezone": data.get("timezone", "Unknown Timezone"),
                    "lat": data.get("latitude"),
                    "lon": data.get("longitude"),
                    "status": "success",
                    "spoken_location": f"You are located in {data.get('city')}, {data.get('region')}, {data.get('country_name')}."
                }
                self._cached_location = loc_info
                self._last_fetch_time = current_time
                return loc_info
        except Exception:
            pass

        # Offline / Connection Failed fallback
        fallback_info = {
            "city": "Unknown",
            "region": "Unknown",
            "country": "Unknown",
            "ip": "Offline / Unavailable",
            "isp": "Unavailable",
            "timezone": "Local System Timezone",
            "status": "offline",
            "spoken_location": "I am unable to determine your precise geolocation at the moment because internet access is unavailable or limited."
        }
        return fallback_info

if __name__ == "__main__":
    svc = LocationAndTimeService()
    print("TIME:", svc.get_time_info())
    print("LOCATION:", svc.get_location_info())
