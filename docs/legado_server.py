#!/usr/bin/env python3
"""cachai: record once, transcribe with every installed whisper model in parallel.

Stdlib only. Shells out to `voxtype transcribe` with a per-model temp config,
so results match what the real dictation daemon would produce.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
MODELS_DIR = Path.home() / ".local/share/voxtype/models"
BASE_CONFIG = Path.home() / ".config/voxtype/config.toml"
PORT = int(os.environ.get("CACHAI_PORT", "47615"))

DONE_RE = re.compile(r'Transcription completed in ([\d.]+)s')
LANG_RE = re.compile(r'auto-detected language: (\w+) \(p = ([\d.]+)\)')
ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')


def list_models():
    out = []
    for p in sorted(MODELS_DIR.glob("ggml-*.bin")):
        name = p.stem.removeprefix("ggml-")
        out.append({
            "name": name,
            "size_mb": round(p.stat().st_size / 1e6),
            "english_only": name.endswith(".en"),
        })
    return out


def make_config(model_path, language, threads, dst):
    text = BASE_CONFIG.read_text()
    text = re.sub(r'(?m)^model = .*$', f'model = "{model_path}"', text, count=1)
    text = re.sub(r'(?m)^language = .*$',
                  f'language = "{language}"\nthreads = {threads}', text, count=1)
    dst.write_text(text)


def transcribe_one(wav, model, language, threads, tmp):
    cfg = tmp / f"{model}.toml"
    make_config(MODELS_DIR / f"ggml-{model}.bin", language, threads, cfg)
    t0 = time.monotonic()
    r = subprocess.run(["voxtype", "-c", str(cfg), "transcribe", str(wav)],
                       capture_output=True, text=True, timeout=600)
    wall = time.monotonic() - t0
    out = ANSI_RE.sub("", r.stdout)
    err = ANSI_RE.sub("", r.stderr)
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    text = ""
    if lines and not lines[-1].startswith(("Loading audio", "Audio format", "Processing")) \
            and " INFO " not in lines[-1] and " WARN " not in lines[-1]:
        text = lines[-1]
    done = DONE_RE.search(out) or DONE_RE.search(err)
    lang = LANG_RE.findall(err)
    res = {
        "model": model,
        "text": text,
        "seconds": float(done.group(1)) if done else round(wall, 2),
        "wall": round(wall, 2),
        "ok": r.returncode == 0,
    }
    if lang:
        res["detected"] = lang[0][0]
        res["p"] = float(lang[0][1])
    if r.returncode != 0:
        res["error"] = (err.strip().splitlines() or ["failed"])[-1][:300]
    return res


def run_all(audio, models, language, sequential):
    with tempfile.TemporaryDirectory(prefix="cachai-") as d:
        tmp = Path(d)
        src = tmp / "in.bin"
        src.write_bytes(audio)
        wav = tmp / "in.wav"
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src),
                            "-ar", "16000", "-ac", "1", "-y", str(wav)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg: " + r.stderr.strip()[-300:])
        cores = os.cpu_count() or 4
        workers = 1 if sequential else max(1, len(models))
        threads = max(1, cores // workers)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(transcribe_one, wav, m, language, threads, tmp)
                    for m in models]
            return [f.result() for f in futs]


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/models":
            return self._json(list_models())
        if self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        if not self.path.startswith("/api/transcribe"):
            return self.send_error(404)
        from urllib.parse import urlparse, parse_qs
        q = parse_qs(urlparse(self.path).query)
        models = [m for m in q.get("models", [""])[0].split(",") if m]
        language = q.get("lang", ["auto"])[0]
        if not re.fullmatch(r"[a-z]{2,3}|auto", language):
            return self._json({"error": "bad language"}, 400)
        installed = {m["name"] for m in list_models()}
        models = [m for m in models if m in installed]
        if not models:
            return self._json({"error": "no valid models selected"}, 400)
        n = int(self.headers.get("Content-Length", 0))
        audio = self.rfile.read(n)
        try:
            res = run_all(audio, models, language, q.get("sequential", ["0"])[0] == "1")
        except Exception as e:  # surface to the UI instead of a bare 500
            return self._json({"error": str(e)}, 500)
        self._json({"results": res})

    def log_message(self, fmt, *args):
        sys.stderr.write("cachai: " + fmt % args + "\n")


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"cachai on http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
