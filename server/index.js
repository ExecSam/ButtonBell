/**
 * ButtonBell backend: HTTP API + WebSocket, event queue, API key auth, rate limit.
 * Listens on 0.0.0.0 so LAN devices can reach it.
 */

require('dotenv').config();
const path = require('path');
const fs = require('fs');
const http = require('http');
const express = require('express');
const { WebSocketServer } = require('ws');

const PORT = parseInt(process.env.PORT || '8787', 10);
const API_KEY = process.env.API_KEY || '';

if (!API_KEY) {
  console.warn('Warning: API_KEY not set. Set it in .env for production.');
}

const MAX_QUEUE = 50;
const RATE_LIMIT_MS = 3000;

const eventQueue = [];
let lastAlertTime = 0;

function generateId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function enqueueEvent(message = 'call') {
  const id = generateId();
  const ts = new Date().toISOString();
  const event = { type: 'alert', id, ts, message };
  eventQueue.push(event);
  if (eventQueue.length > MAX_QUEUE) eventQueue.shift();
  return event;
}

const app = express();
app.use(express.json());

function requireApiKey(req, res, next) {
  const key = req.headers['x-api-key'];
  if (!API_KEY || key === API_KEY) return next();
  res.status(401).json({ ok: false, error: 'Invalid or missing API key' });
}

// Serve static files; inject API_KEY into index.html
app.get('/', (req, res) => {
  const file = path.join(__dirname, 'public', 'index.html');
  let html = fs.readFileSync(file, 'utf8');
  html = html.replace('__API_KEY__', API_KEY ? JSON.stringify(API_KEY) : 'null');
  res.setHeader('Content-Type', 'text/html');
  res.send(html);
});

app.use(express.static(path.join(__dirname, 'public'), { index: false }));

app.post('/api/alert', requireApiKey, (req, res) => {
  const now = Date.now();
  if (now - lastAlertTime < RATE_LIMIT_MS) {
    return res.status(429).json({
      ok: false,
      error: 'Rate limited',
      retryAfter: Math.ceil((RATE_LIMIT_MS - (now - lastAlertTime)) / 1000),
    });
  }
  lastAlertTime = now;
  const body = req.body || {};
  const message = body.message || 'call';
  const event = enqueueEvent(message);
  broadcast(event);
  res.json({
    ok: true,
    eventId: event.id,
    queued: false,
  });
});

const server = http.createServer(app);
const wss = new WebSocketServer({ noServer: true });

const authenticatedClients = new Set();

server.on('upgrade', (request, socket, head) => {
  const pathname = new URL(request.url || '', `http://${request.headers.host}`).pathname;
  if (pathname === '/ws') {
    wss.handleUpgrade(request, socket, head, (ws) => {
      wss.emit('connection', ws, request);
    });
  } else {
    socket.destroy();
  }
});

wss.on('connection', (ws, request) => {
  let authenticated = false;
  ws.on('message', (raw) => {
    try {
      const data = JSON.parse(raw.toString());
      if (data.type === 'auth') {
        if (API_KEY && data.apiKey === API_KEY) {
          authenticated = true;
          authenticatedClients.add(ws);
          ws.send(JSON.stringify({ type: 'auth', ok: true }));
        } else {
          ws.send(JSON.stringify({ type: 'auth', ok: false }));
          ws.close();
        }
        return;
      }
      if (data.type === 'sinceId' && authenticated) {
        const since = eventQueue.findIndex((e) => e.id === data.sinceId);
        const toSend = since === -1 ? eventQueue : eventQueue.slice(since + 1);
        toSend.forEach((ev) => ws.send(JSON.stringify(ev)));
        return;
      }
    } catch (_) {}
  });
  ws.on('close', () => {
    if (authenticated) authenticatedClients.delete(ws);
  });
});

function broadcast(event) {
  const payload = JSON.stringify(event);
  authenticatedClients.forEach((client) => {
    if (client.readyState === 1) client.send(payload);
  });
}

server.listen(PORT, '0.0.0.0', () => {
  console.log(`ButtonBell server listening on http://0.0.0.0:${PORT}`);
  console.log(`Web UI: http://<this-machine-ip>:${PORT} or http://cool.sam:${PORT} (if DNS set)`);
});
