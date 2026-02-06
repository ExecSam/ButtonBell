# ButtonBell — Local Call Button System

A two-part system: a **web page** (e.g. on your mum’s phone) with one big “Press to alert” button, and a **Windows tray app** on your PC that shows a native toast when the button is pressed. Everything runs on your **local network**; no cloud.

## Repo structure

```
ButtonBell/
├── server/           # Node.js backend (Express + WebSocket)
│   ├── public/       # Web UI (served by backend)
│   ├── .env.example
│   └── ...
├── tray-app/         # Windows system-tray client (Python)
│   ├── .env.example
│   └── ...
└── README.md         # This file
```

## Architecture

- **Backend** (`server/`): HTTP API + WebSocket on one port (default **8787**). Listens on `0.0.0.0` so phones/other devices on LAN can reach it. Handles `POST /api/alert` (with API key + rate limit), queues last 50 events, and pushes alerts to the tray app over WebSocket.
- **Web UI**: Served by the backend at `http://<server-ip>:8787/`. One large button; on press it calls the backend and shows “Sent” with a short cooldown.
- **Tray app** (`tray-app/`): Connects to the backend via WebSocket, shows a system-tray icon with menu (Test notification, status, Quit), and displays a Windows toast for each alert.

---

## 1. Install and run the backend

**Requirements:** Node.js 18+.

```bash
cd server
cp .env.example .env
# Edit .env: set API_KEY to a secret string (e.g. a long random password)
npm install
npm start
```

Server listens on `http://0.0.0.0:8787`. From another device on the same LAN, open `http://<this-PC-IP>:8787` (or `http://cool.sam:8787` if you set up local DNS).

---

## 2. Run the tray app (Windows)

**Requirements:** Python 3.10+ on Windows.

```bash
cd tray-app
cp .env.example .env
# Edit .env: set SERVER_WS_URL (e.g. ws://192.168.1.100:8787/ws) and API_KEY (same as server)
pip install -r requirements.txt
python main.py
```

The app sits in the system tray. Use the menu to test a notification, see connection status, or quit.

**Package as EXE (optional):**

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name ButtonBellTray main.py
```

The `.exe` will be in `dist/`. To add an icon: run `python create_icon.py` in `tray-app` to generate `icon.ico`, then add `--icon=icon.ico` to the PyInstaller command. You can add the exe to Windows startup (see “Start on boot” below).

---

## 3. Test end-to-end on LAN

1. On the PC (or home server) that runs the backend: start the server (`npm start` in `server/`).
2. On the same or another PC: start the tray app (`python main.py` in `tray-app/`). Ensure `SERVER_WS_URL` in tray-app’s `.env` points to the backend (e.g. `ws://192.168.1.100:8787/ws`).
3. On a phone (same Wi‑Fi): open `http://<server-ip>:8787` (or `http://cool.sam:8787`). Tap the big button.
4. You should see a Windows toast: “Mum Alert — Button pressed at HH:MM:SS”.

---

## 4. Local domain (e.g. `cool.sam`)

To use a name like `cool.sam` instead of an IP:

- **Option A — Router / Pi-hole DNS:** Add a local DNS record so `cool.sam` resolves to the PC running the server (e.g. `192.168.1.100`). Then the phone can open `http://cool.sam:8787`.
- **Option B — Hosts file on phone:** Possible on some devices but often impractical (e.g. Android requires root). Prefer Option A.

**Firewall:** Allow inbound TCP on port **8787** for the machine running the server so other LAN devices can connect.

---

## 5. Start on boot (tray app)

- **Manual:** Put `ButtonBellTray.exe` (or a shortcut) in the Windows Startup folder:  
  `Win+R` → `shell:startup` → paste shortcut.
- **Toggle in app:** The tray menu includes “Start on boot” (writes/removes a Registry entry under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`).

---

## Security

- **API key:** The web client and tray app both use the same secret (`API_KEY` in `.env`). The backend rejects requests without the correct `x-api-key` (HTTP) or auth message (WebSocket). Keep `.env` out of git (use `.env.example` as a template).
- **Rate limit:** Button presses are ignored if within 3 seconds of the previous one to avoid accidental double-press or spam.

---

## API summary

| Endpoint / protocol | Purpose |
|---------------------|--------|
| `GET /`             | Web UI (single-page button). |
| `POST /api/alert`   | Trigger alert. Header: `x-api-key: <SECRET>`. Body: `{ "source": "web", "message": "call" }`. |
| `WebSocket /ws`     | Tray app connects; sends `{ type: "auth", apiKey: "..." }` first; receives `{ type: "alert", id, ts, message }`. |

Events are queued (last 50). When the tray app reconnects, it can request events since a given id and the server replays them.
