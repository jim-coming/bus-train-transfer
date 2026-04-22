from flask import Flask, render_template, request
import requests
from datetime import datetime

app = Flask(__name__)

APP_ID = 'b11213017-958e6f5b-cb34-4641'
APP_KEY = '4ea8cbb4-1fec-4782-9aea-9d00cb4f4e0d'

# ── 縣市對應設定（新增高鐵站代碼）──────────────────────────────
CITY_CONFIG = {
    'Keelung': {
        'label': '基隆',
        'tra_station': '0900',
        'thsr_station': None,          # 基隆無高鐵站
        'thsr_label': None,
    },
    'Hsinchu': {
        'label': '新竹',
        'tra_station': '1020',
        'thsr_station': 'THSR-1000',   # 高鐵新竹站
        'thsr_label': '高鐵新竹',
    },
    'Chiayi': {
        'label': '嘉義',
        'tra_station': '5000',
        'thsr_station': 'THSR-5000',   # 高鐵嘉義站
        'thsr_label': '高鐵嘉義',
    },
}

# ── Token（簡易模組層級快取）────────────────────────────────────
_token_cache = {'token': None, 'expires_at': 0}

def get_token():
    now = datetime.now().timestamp()
    if _token_cache['token'] and now < _token_cache['expires_at']:
        return _token_cache['token']

    url = 'https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token'
    payload = {
        'grant_type': 'client_credentials',
        'client_id': APP_ID,
        'client_secret': APP_KEY,
    }
    try:
        res = requests.post(url, data=payload, headers={'Accept': 'application/json'}, timeout=10)
        res.raise_for_status()
        data = res.json()
        _token_cache['token'] = data.get('access_token')
        _token_cache['expires_at'] = now + data.get('expires_in', 1800) - 60
        return _token_cache['token']
    except Exception:
        return None

# ── 共用 GET helper ──────────────────────────────────────────────
def api_get(url, token):
    headers = {'Authorization': f'Bearer {token}'}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()
        return res.json()
    except Exception:
        return []

# ── 公車末班資訊 ────────────────────────────────────────────────
def fetch_bus_routes(token, city):
    url = f'https://tdx.transportdata.tw/api/basic/v2/Bus/FirstLastTripInfo/City/{city}?$format=JSON'
    return api_get(url, token)

# ── 台鐵查詢 ────────────────────────────────────────────────────
def fetch_tra_after_time(token, station_code, after_time):
    today = datetime.today().strftime('%Y-%m-%d')
    url = (
        f'https://tdx.transportdata.tw/api/basic/v2/Rail/TRA/'
        f'DailyTimetable/Station/{station_code}/{today}?$format=JSON'
    )
    data = api_get(url, token)
    result = []
    for train in data:
        dep_time = train.get('DepartureTime', '')
        if dep_time and dep_time > after_time:
            result.append({
                'DepartureTime': dep_time,
                'TrainType': train.get('TrainTypeName', {}).get('Zh_tw', '未知車種'),
                'TrainNo': train.get('TrainNo', ''),
                'Destination': train.get('DestinationStationName', {}).get('Zh_tw', '未知'),
            })
    return result

# ── 高鐵查詢 ────────────────────────────────────────────────────
def fetch_thsr_after_time(token, thsr_station, after_time):
    if not thsr_station:
        return []
    today = datetime.today().strftime('%Y-%m-%d')
    url = (
        f'https://tdx.transportdata.tw/api/basic/v2/Rail/THSR/'
        f'DailyTimetable/OD/{thsr_station}/to/THSR-3000/{today}?$format=JSON'
    )
    data = api_get(url, token)
    result = []
    for train in (data if isinstance(data, list) else []):
        stops = train.get('StopTimes', [])
        if not stops:
            continue
        dep_time = stops[0].get('DepartureTime', '')
        if dep_time and dep_time > after_time:
            destination = stops[-1].get('StationName', {}).get('Zh_tw', '未知')
            result.append({
                'DepartureTime': dep_time,
                'TrainNo': train.get('TrainNo', ''),
                'Destination': destination,
            })
    return result

# ── 路由 ────────────────────────────────────────────────────────
@app.route('/', methods=['GET', 'POST'])
def index():
    cities = list(CITY_CONFIG.keys())
    selected_city = request.form.get('city')
    selected_route_id = request.form.get('route_id')

    token = get_token()
    bus_routes = []
    selected_route = None
    last_time = ''
    tra_trains = []
    thsr_trains = []
    has_thsr = False

    if token and selected_city and selected_city in CITY_CONFIG:
        cfg = CITY_CONFIG[selected_city]
        bus_routes = fetch_bus_routes(token, selected_city)

        route_map = {
            f"{r['RouteName']['Zh_tw']} ({r['RouteID']}) [{r['Direction']}]": r
            for r in bus_routes
        }

        if selected_route_id and selected_route_id in route_map:
            selected_route = route_map[selected_route_id]
            last_time = selected_route['FirstLastTrips'][0]['LastTripDepTime']

            tra_trains = fetch_tra_after_time(token, cfg['tra_station'], last_time)

            if cfg['thsr_station']:
                has_thsr = True
                thsr_trains = fetch_thsr_after_time(token, cfg['thsr_station'], last_time)

    return render_template(
        'index.html',
        cities=cities,
        city_config=CITY_CONFIG,
        selected_city=selected_city,
        bus_routes=bus_routes,
        selected_route=selected_route,
        last_time=last_time,
        tra_trains=tra_trains,
        thsr_trains=thsr_trains,
        has_thsr=has_thsr,
    )

if __name__ == '__main__':
    app.run(debug=True)
