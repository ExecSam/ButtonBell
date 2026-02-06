"""
ButtonBell tray app: system-tray icon, WebSocket client, Windows toast on alert.
Run on Windows 10/11. Menu: Test notification, Status, Start on boot, Quit.
"""

import json
import os
import sys
import threading
import time
import winreg
from pathlib import Path

import PIL.Image
import pystray
from dotenv import load_dotenv
from websocket import WebSocketApp
from winotify import Notification, audio

load_dotenv()

SERVER_WS_URL = os.environ.get("SERVER_WS_URL", "").strip()
API_KEY = os.environ.get("API_KEY", "").strip()

APP_ID = "ButtonBell.CallButton"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "ButtonBellTray"

connection_state = "Disconnected"  # "Connected" | "Disconnected"
last_events = []  # list of {id, ts, message}, max 10
last_event_id = None  # for sinceId replay after reconnect
last_events_lock = threading.Lock()
icon_ref = None  # pystray Icon, set when created
ws_thread = None
ws_app = None
reconnect_delay = 2.0
max_reconnect_delay = 60.0


def get_icon_image():
    """Simple bell-like icon: blue circle with white highlight."""
    size = 64
    img = PIL.Image.new("RGBA", (size, size), (0, 0, 0, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    # Circle (bell body)
    d.ellipse([4, 4, size - 4, size - 4], fill=(59, 130, 246, 255), outline=(30, 64, 175, 255))
    # Small inner circle (highlight)
    d.ellipse([size // 4, size // 4, size // 2, size // 2], fill=(255, 255, 255, 180))
    return img


def show_toast(title: str, body: str, sound: bool = True):
    try:
        toast = Notification(
            app_id=APP_ID,
            title=title,
            msg=body,
        )
        if sound:
            toast.set_audio(audio.Default, loop=False)
        toast.show()
    except Exception as e:
        sys.stderr.write(f"Toast error: {e}\n")


def on_ws_message(ws, message):
    global last_event_id
    try:
        data = json.loads(message)
        if data.get("type") == "auth" and data.get("ok"):
            with last_events_lock:
                sid = last_event_id
            if sid:
                ws.send(json.dumps({"type": "sinceId", "sinceId": sid}))
            return
        if data.get("type") == "alert":
            ev_id = data.get("id", "")
            ts = data.get("ts", "")
            msg = data.get("message", "call")
            try:
                from datetime import datetime
                t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                time_str = t.strftime("%H:%M:%S")
            except Exception:
                time_str = ts
            with last_events_lock:
                last_event_id = ev_id
                last_events.append({"id": ev_id, "ts": ts, "message": msg})
                if len(last_events) > 10:
                    last_events.pop(0)
            show_toast("Mum Alert", f"Button pressed at {time_str}")
            if icon_ref:
                icon_ref.update_menu()
    except Exception as e:
        sys.stderr.write(f"WS message error: {e}\n")


def on_ws_open(ws):
    global connection_state, reconnect_delay
    connection_state = "Connected"
    reconnect_delay = 2.0  # reset backoff on successful connect
    ws.send(json.dumps({"type": "auth", "apiKey": API_KEY}))
    if icon_ref:
        icon_ref.update_menu()


def on_ws_close(_, close_status_code, close_msg):
    global connection_state
    connection_state = "Disconnected"
    if icon_ref:
        icon_ref.update_menu()


def on_ws_error(_, error):
    pass  # reconnect handles it


def run_ws():
    global ws_app, reconnect_delay
    while True:
        if not SERVER_WS_URL or not API_KEY:
            time.sleep(5)
            continue
        try:
            ws_app = WebSocketApp(
                SERVER_WS_URL,
                on_message=on_ws_message,
                on_open=on_ws_open,
                on_close=on_ws_close,
                on_error=on_ws_error,
            )
            ws_app.run_forever(ping_interval=30, ping_timeout=10)
        except Exception as e:
            sys.stderr.write(f"WS error: {e}\n")
        connection_state = "Disconnected"
        if icon_ref:
            icon_ref.update_menu()
        time.sleep(min(reconnect_delay, max_reconnect_delay))
        reconnect_delay = min(reconnect_delay * 1.5, max_reconnect_delay)


def start_ws_thread():
    global ws_thread
    ws_thread = threading.Thread(target=run_ws, daemon=True)
    ws_thread.start()


def get_start_on_boot():
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ
        )
        try:
            winreg.QueryValueEx(key, RUN_VALUE)
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def set_start_on_boot(enabled: bool):
    try:
        if enabled:
            if getattr(sys, "frozen", False):
                exe = sys.executable
            else:
                exe = f'"{sys.executable}" "{Path(__file__).resolve()}"'
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, exe)
            winreg.CloseKey(key)
        else:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            )
            try:
                winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass
            winreg.CloseKey(key)
    except Exception as e:
        sys.stderr.write(f"Start-on-boot error: {e}\n")


def on_test_notification(icon_obj, _):
    show_toast("Mum Alert", "Test notification at " + time.strftime("%H:%M:%S"))


def on_quit(icon_obj, _):
    icon_obj.stop()


def status_text():
    with last_events_lock:
        if last_events:
            e = last_events[-1]
            ts = e.get("ts", "")[:19].replace("T", " ")
            return f"Last: {ts}"
    return "No alerts yet"


def make_menu():
    return pystray.Menu(
        pystray.MenuItem(lambda _: f"Status: {connection_state}", None, enabled=False),
        pystray.MenuItem(lambda _: status_text(), None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Test notification", on_test_notification),
        pystray.MenuItem(
            "Start on boot",
            lambda icon_obj, _: toggle_start_on_boot(icon_obj),
            checked=lambda _: get_start_on_boot(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )


def toggle_start_on_boot(icon_obj):
    current = get_start_on_boot()
    set_start_on_boot(not current)
    icon_obj.update_menu()


def main():
    global icon_ref
    if not SERVER_WS_URL or not API_KEY:
        print("Set SERVER_WS_URL and API_KEY in .env (see .env.example)")
        sys.exit(1)
    image = get_icon_image()
    icon_ref = pystray.Icon(
        "ButtonBell",
        image,
        "ButtonBell",
        make_menu(),
    )
    start_ws_thread()
    icon_ref.run()


if __name__ == "__main__":
    main()
