#!/usr/bin/env python3
import os, signal, subprocess, threading
from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

ICECAST_URL = "icecast://source:hackme@localhost:8000/radio"
HACKRF_DEVICE = "driver=hackrf"
RX_FM_OPTS = '-M wbfm -s 200000 -r 32000 -g "LNA=40,VGA=40,AMP=0" -E dc'

state = {
    "freq": 94700000,
    "process": None,
    "lock": threading.Lock(),
    "running": False,
    "listener": None,  # 現在聴いている人の名前
    "station": None,   # 現在の局名
}

STATIONS = [
    {"name": "FM Haro!",   "freq": 76100000},
    {"name": "NHK-FM",     "freq": 82100000},
    {"name": "FM station", "freq": 94700000},
]

HTML = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radio UI</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700&family=Noto+Sans+JP:wght@300;400;700&display=swap');

  :root {
    --bg: #0a0a0f;
    --surface: #13131a;
    --border: #2a2a3a;
    --accent: #00e5ff;
    --accent2: #ff6b35;
    --text: #e0e0f0;
    --muted: #606080;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Noto Sans JP', sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 24px 16px;
  }

  h1 {
    font-family: 'Orbitron', sans-serif;
    font-size: 1.8rem;
    letter-spacing: 0.15em;
    color: var(--accent);
    text-shadow: 0 0 20px rgba(0,229,255,0.4);
    margin-bottom: 8px;
  }

  .subtitle { color: var(--muted); font-size: 0.85rem; margin-bottom: 32px; }

  /* 名前入力画面 */
  #nameScreen {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 32px;
    width: 100%;
    max-width: 380px;
    text-align: center;
  }

  #nameScreen h2 {
    font-family: 'Orbitron', sans-serif;
    font-size: 1rem;
    color: var(--accent);
    margin-bottom: 20px;
    letter-spacing: 0.1em;
  }

  #nameInput {
    width: 100%;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 16px;
    color: var(--text);
    font-family: 'Noto Sans JP', sans-serif;
    font-size: 1rem;
    margin-bottom: 16px;
    outline: none;
    transition: border-color 0.2s;
  }

  #nameInput:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(0,229,255,0.15);
  }

  .btn-primary {
    background: var(--accent);
    color: #000;
    border: none;
    border-radius: 8px;
    padding: 12px 32px;
    font-family: 'Orbitron', sans-serif;
    font-size: 0.9rem;
    font-weight: 700;
    cursor: pointer;
    letter-spacing: 0.08em;
    transition: opacity 0.2s, transform 0.1s;
    width: 100%;
  }

  .btn-primary:hover { opacity: 0.85; }
  .btn-primary:active { transform: scale(0.98); }

  /* メイン画面 */
  #mainScreen { display: none; width: 100%; max-width: 480px; }

  .user-badge {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 20px;
    padding: 10px 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 0.85rem;
    color: var(--muted);
  }

  .user-badge span { color: var(--accent); font-weight: 700; }

  .now-playing {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    margin-bottom: 20px;
    text-align: center;
    min-height: 90px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 6px;
  }

  .now-playing .label {
    font-size: 0.75rem;
    color: var(--muted);
    letter-spacing: 0.1em;
    text-transform: uppercase;
  }

  .now-playing .info { font-size: 1rem; color: var(--text); }
  .now-playing .info.active { color: var(--accent); font-weight: 700; }
  .now-playing .who { font-size: 0.8rem; color: var(--muted); }

  .status-dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--muted);
    display: inline-block;
    margin-right: 6px;
  }

  .status-dot.live {
    background: #00ff88;
    box-shadow: 0 0 8px rgba(0,255,136,0.6);
    animation: pulse 1.5s infinite;
  }

  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }

  .stations { display: flex; flex-direction: column; gap: 10px; margin-bottom: 20px; }

  .station-btn {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 20px;
    color: var(--text);
    font-family: 'Noto Sans JP', sans-serif;
    font-size: 1rem;
    cursor: pointer;
    display: flex;
    justify-content: space-between;
    align-items: center;
    transition: border-color 0.2s, background 0.2s;
  }

  .station-btn:hover:not(:disabled) {
    border-color: var(--accent);
    background: rgba(0,229,255,0.05);
  }

  .station-btn.active {
    border-color: var(--accent);
    background: rgba(0,229,255,0.08);
    color: var(--accent);
  }

  .station-btn:disabled { opacity: 0.4; cursor: not-allowed; }
  .station-btn.active .station-freq { color: var(--accent); }

  .station-freq {
    font-size: 0.8rem;
    color: var(--muted);
    font-family: 'Orbitron', sans-serif;
  }

  .btn-stop {
    background: transparent;
    border: 1px solid var(--accent2);
    border-radius: 10px;
    padding: 14px;
    color: var(--accent2);
    font-family: 'Orbitron', sans-serif;
    font-size: 0.85rem;
    font-weight: 700;
    cursor: pointer;
    width: 100%;
    letter-spacing: 0.08em;
    transition: background 0.2s;
    margin-bottom: 20px;
  }

  .btn-stop:hover:not(:disabled) { background: rgba(255,107,53,0.1); }
  .btn-stop:disabled { opacity: 0.3; cursor: not-allowed; }

  .player-wrap {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    margin-bottom: 16px;
  }

  audio { width: 100%; }

  .error-msg {
    color: var(--accent2);
    font-size: 0.85rem;
    text-align: center;
    min-height: 20px;
    margin-bottom: 8px;
  }
</style>
</head>
<body>
<h1>📻 RADIO</h1>
<p class="subtitle">HackRF FM Stream — Hamamatsu</p>

<!-- 名前入力画面 -->
<div id="nameScreen">
  <h2>ENTER YOUR NAME</h2>
  <input id="nameInput" type="text" placeholder="名前を入力してください" maxlength="20">
  <button class="btn-primary" onclick="enterName()">入室する</button>
</div>

<!-- メイン画面 -->
<div id="mainScreen">
  <div class="user-badge">👤 <span id="myName"></span> としてログイン中</div>

  <div class="now-playing">
    <div class="label"><span class="status-dot" id="statusDot"></span>NOW PLAYING</div>
    <div class="info" id="nowInfo">停止中</div>
    <div class="who" id="listenerInfo"></div>
  </div>

  <div class="error-msg" id="errMsg"></div>

  <div class="stations">
    {% for s in stations %}
    <button class="station-btn" data-freq="{{ s.freq }}" onclick="tune({{ s.freq }}, '{{ s.name }}')">
      <span>{{ s.name }}</span>
      <span class="station-freq">{{ "%.1f"|format(s.freq / 1e6) }} MHz</span>
    </button>
    {% endfor %}
  </div>

  <button class="btn-stop" id="stopBtn" disabled onclick="stopRadio()">⏹ STOP</button>

  <div class="player-wrap">
    <audio id="player" controls>
      <source id="audioSrc" src="http://yoshu.raspi.lan/radio" type="audio/mpeg">
    </audio>
  </div>
</div>

<script>
let myName = '';

function enterName() {
  const v = document.getElementById('nameInput').value.trim();
  if (!v) return;
  myName = v;
  document.getElementById('myName').textContent = myName;
  document.getElementById('nameScreen').style.display = 'none';
  document.getElementById('mainScreen').style.display = 'block';
  pollStatus();
}

document.getElementById('nameInput').addEventListener('keydown', e => {
  if (e.key === 'Enter') enterName();
});

function setError(msg) {
  document.getElementById('errMsg').textContent = msg;
}

async function tune(freq, stationName) {
  setError('');
  const r = await fetch('/tune', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ freq, name: myName })
  });
  const data = await r.json();
  if (!data.ok) { setError(data.error || 'エラー'); return; }
  pollStatus();
}

async function stopRadio() {
  setError('');
  const r = await fetch('/stop', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ name: myName })
  });
  const data = await r.json();
  if (!data.ok) { setError(data.error || 'エラー'); }
  pollStatus();
}

async function pollStatus() {
  try {
    const r = await fetch('/status');
    const data = await r.json();

    const dot = document.getElementById('statusDot');
    const nowInfo = document.getElementById('nowInfo');
    const listenerInfo = document.getElementById('listenerInfo');
    const stopBtn = document.getElementById('stopBtn');

    dot.className = 'status-dot' + (data.running ? ' live' : '');

    if (data.running) {
      nowInfo.textContent = data.station || '受信中';
      nowInfo.className = 'info active';
      listenerInfo.textContent = data.listener ? `${data.listener}さんが聴いています` : '';
    } else {
      nowInfo.textContent = '停止中';
      nowInfo.className = 'info';
      listenerInfo.textContent = '';
    }

    const isMine = data.listener === myName;
    stopBtn.disabled = !isMine;

    document.querySelectorAll('.station-btn').forEach(btn => {
      const freq = parseInt(btn.dataset.freq);
      btn.classList.toggle('active', data.running && freq === data.freq);
      btn.disabled = data.running && !isMine;
    });

  } catch(e) {}
}

pollStatus();
setInterval(pollStatus, 5000);
</script>
</body>
</html>"""


def kill_proc():
    p = state["process"]
    if p:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            p.wait(timeout=3)
        except Exception:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except Exception:
                pass
        state["process"] = None
        state["running"] = False
        state["listener"] = None
        state["station"] = None


def start_proc(freq, listener, station_name):
    cmd = (
        f'rx_fm -f {freq} {RX_FM_OPTS} -d "{HACKRF_DEVICE}" - | '
        f'ffmpeg -f s16le -ar 32000 -ac 1 -i - '
        f'-content_type audio/mpeg -f mp3 {ICECAST_URL}'
    )
    state["process"] = subprocess.Popen(
        cmd, shell=True, preexec_fn=os.setsid,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    state["freq"] = freq
    state["running"] = True
    state["listener"] = listener
    state["station"] = station_name


@app.route("/")
def index():
    return render_template_string(HTML, stations=STATIONS)


@app.route("/tune", methods=["POST"])
def tune():
    body = request.get_json()
    freq = int(body.get("freq", 94700000))
    name = body.get("name", "").strip()

    station = next((s for s in STATIONS if s["freq"] == freq), None)
    if not station:
        return jsonify(ok=False, error="無効な周波数")

    with state["lock"]:
        # プロセスが生きているか確認
        p = state["process"]
        is_running = p is not None and p.poll() is None
        if is_running:
            current = state["listener"]
            if current and current != name:
                return jsonify(ok=False, error=f"{current}さんが聴いています")
        kill_proc()
        start_proc(freq, name, station["name"])

    return jsonify(ok=True, freq=freq)


@app.route("/stop", methods=["POST"])
def stop():
    body = request.get_json()
    name = body.get("name", "").strip()

    with state["lock"]:
        p = state["process"]
        is_running = p is not None and p.poll() is None
        if is_running and state["listener"] != name:
            return jsonify(ok=False, error="あなたは停止できません")
        kill_proc()

    return jsonify(ok=True)


@app.route("/status")
def status():
    with state["lock"]:
        p = state["process"]
        running = p is not None and p.poll() is None
        if not running:
            state["running"] = False
            state["listener"] = None
            state["station"] = None
        return jsonify(
            running=running,
            freq=state["freq"],
            listener=state["listener"],
            station=state["station"],
        )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
