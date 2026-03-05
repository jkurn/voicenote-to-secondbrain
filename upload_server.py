#!/usr/bin/env python3.11
"""
Local upload server — run on your Mac, open the URL on your Samsung S23,
and upload voice recordings directly into the pipeline inbox.

Usage:
    python3.11 upload_server.py          # starts on port 8080
    python3.11 upload_server.py --port 9000

Then open http://<your-mac-ip>:8080 on your phone's browser.
"""

import argparse
import socket
import os
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_header
import cgi

INBOX_DIR = Path(__file__).resolve().parent / "inbox"

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<title>Voice Note Upload</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    background: #0a0a0a; color: #e0e0e0;
    min-height: 100vh; display: flex; flex-direction: column;
    align-items: center; justify-content: center; padding: 20px;
  }
  h1 { font-size: 1.5rem; margin-bottom: 8px; color: #fff; }
  .subtitle { color: #888; margin-bottom: 32px; font-size: 0.9rem; }
  .upload-area {
    width: 100%; max-width: 400px; border: 2px dashed #333;
    border-radius: 16px; padding: 40px 20px; text-align: center;
    cursor: pointer; transition: border-color 0.2s, background 0.2s;
  }
  .upload-area:active, .upload-area.dragover {
    border-color: #4a9eff; background: #111;
  }
  .upload-area .icon { font-size: 3rem; margin-bottom: 12px; }
  .upload-area p { color: #888; }
  input[type="file"] { display: none; }
  .status {
    margin-top: 24px; width: 100%; max-width: 400px;
    font-size: 0.85rem; text-align: center;
  }
  .status .item {
    padding: 8px 12px; margin: 4px 0; border-radius: 8px;
    background: #1a1a1a;
  }
  .item.success { border-left: 3px solid #4caf50; }
  .item.error { border-left: 3px solid #f44336; }
  .item.uploading { border-left: 3px solid #ff9800; }
  .progress {
    width: 100%; max-width: 400px; height: 4px; background: #222;
    border-radius: 2px; margin-top: 16px; overflow: hidden; display: none;
  }
  .progress-bar {
    height: 100%; background: #4a9eff; width: 0%;
    transition: width 0.3s;
  }
</style>
</head>
<body>
  <h1>Voice Note Upload</h1>
  <p class="subtitle">Drop files here from your Samsung</p>

  <div class="upload-area" id="dropZone" onclick="fileInput.click()">
    <div class="icon">🎙️</div>
    <p>Tap to select recordings</p>
    <p style="margin-top:8px; font-size:0.75rem; color:#555;">
      .m4a, .mp3, .wav, .ogg, .webm
    </p>
  </div>

  <input type="file" id="fileInput" multiple
    accept=".m4a,.mp3,.wav,.ogg,.webm,audio/*">

  <div class="progress" id="progressContainer">
    <div class="progress-bar" id="progressBar"></div>
  </div>

  <div class="status" id="status"></div>

<script>
const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');
const statusDiv = document.getElementById('status');
const progressContainer = document.getElementById('progressContainer');
const progressBar = document.getElementById('progressBar');

fileInput.addEventListener('change', () => uploadFiles(fileInput.files));

dropZone.addEventListener('dragover', e => {
  e.preventDefault(); dropZone.classList.add('dragover');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
dropZone.addEventListener('drop', e => {
  e.preventDefault(); dropZone.classList.remove('dragover');
  uploadFiles(e.dataTransfer.files);
});

async function uploadFiles(files) {
  const total = files.length;
  if (!total) return;
  progressContainer.style.display = 'block';
  let done = 0;

  for (const file of files) {
    const id = addStatus(file.name, 'uploading', 'Uploading...');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch('/upload', { method: 'POST', body: form });
      const data = await res.json();
      if (res.ok) {
        updateStatus(id, 'success', data.message || 'Done');
      } else {
        updateStatus(id, 'error', data.error || 'Failed');
      }
    } catch (err) {
      updateStatus(id, 'error', err.message);
    }
    done++;
    progressBar.style.width = ((done / total) * 100) + '%';
  }
  fileInput.value = '';
}

function addStatus(name, cls, msg) {
  const el = document.createElement('div');
  el.className = 'item ' + cls;
  el.innerHTML = '<strong>' + name + '</strong> — ' + msg;
  el.id = 'st-' + Math.random().toString(36).slice(2);
  statusDiv.prepend(el);
  return el.id;
}

function updateStatus(id, cls, msg) {
  const el = document.getElementById(id);
  if (el) {
    el.className = 'item ' + cls;
    const name = el.querySelector('strong').textContent;
    el.innerHTML = '<strong>' + name + '</strong> — ' + msg;
  }
}
</script>
</body>
</html>"""


class UploadHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_PAGE.encode())

    def do_POST(self):
        if self.path != "/upload":
            self.send_json(404, {"error": "Not found"})
            return

        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self.send_json(400, {"error": "Expected multipart/form-data"})
            return

        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": content_type},
        )

        file_item = form["file"]
        if not file_item.filename:
            self.send_json(400, {"error": "No file provided"})
            return

        filename = Path(file_item.filename).name  # sanitize
        dest = INBOX_DIR / filename

        # Handle duplicate filenames
        if dest.exists():
            stem = dest.stem
            suffix = dest.suffix
            counter = 1
            while dest.exists():
                dest = INBOX_DIR / f"{stem}_{counter}{suffix}"
                counter += 1

        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            f.write(file_item.file.read())

        size_mb = dest.stat().st_size / (1024 * 1024)
        self.send_json(200, {
            "message": f"Uploaded ({size_mb:.1f} MB)",
            "filename": dest.name,
        })

    def send_json(self, code, data):
        import json
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        print(f"  {args[0]}")


def get_local_ip():
    """Get the Mac's local IP on the WiFi network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "localhost"
    finally:
        s.close()


def main():
    parser = argparse.ArgumentParser(description="Upload server for voice notes")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    INBOX_DIR.mkdir(parents=True, exist_ok=True)

    ip = get_local_ip()
    server = HTTPServer(("0.0.0.0", args.port), UploadHandler)

    print(f"\n  Voice Note Upload Server")
    print(f"  ========================")
    print(f"  Open this on your phone:")
    print(f"")
    print(f"    http://{ip}:{args.port}")
    print(f"")
    print(f"  Files land in: {INBOX_DIR}")
    print(f"  Press Ctrl+C to stop\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
