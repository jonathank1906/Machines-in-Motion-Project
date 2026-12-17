"""Manual stress test for the emergency stop (Section 7.3, HIL-5).

Run against the live system, NOT with pytest:
    python scripts/estop_stress.py
"""
import threading
import time
from collections import Counter

import requests

BASE_URL = "http://localhost:8000/api"
LOCO_ID = "60337"
results = Counter()


def flood_speed():
    for _ in range(100):
        response = requests.post(f"{BASE_URL}/loco/{LOCO_ID}/speed/30")
        results[response.status_code] += 1


if __name__ == "__main__":
    print("Sending 100 speed requests...")
    flood = threading.Thread(target=flood_speed)
    flood.start()
    time.sleep(0.5)
    response = requests.post(f"{BASE_URL}/estop")
    print(f"Emergency stop sent (HTTP {response.status_code}). Watch the wheels.")
    flood.join()
    other = sum(results.values()) - results[200] - results[409]
    print(f"Speed requests: {results[200]} accepted, {results[409]} rejected (409), {other} other")
    print("Reset afterwards with: POST /api/estop/reset")