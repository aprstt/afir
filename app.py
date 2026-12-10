import os
import re
import shutil
import tempfile
from urllib.parse import urlparse

from flask import Flask, jsonify, request, send_file, send_from_directory, after_this_request
import yt_dlp

app = Flask(__name__, static_folder=None)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Hanya domain ini yang boleh (cegah penyalahgunaan server)
ALLOWED_HOSTS = (
    "tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
    "facebook.com", "fb.watch", "fb.com", "m.facebook.com",
)


def valid_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    host = p.hostname.lower()
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.post("/api/info")
def info():
    url = (request.json or {}).get("url", "").strip()
    if not valid_url(url):
        return jsonify(error="Link harus dari TikTok atau Facebook."), 400
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True}) as ydl:
            d = ydl.extract_info(url, download=False)
    except Exception as e:
        msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e))[:200]
        return jsonify(error=f"Gagal ambil video. Pastikan link publik. ({msg})"), 422
    return jsonify(
        title=d.get("title") or "video",
        thumbnail=d.get("thumbnail"),
        uploader=d.get("uploader"),
        duration=d.get("duration"),
    )


@app.get("/api/download")
def download():
    url = request.args.get("url", "").strip()
    audio_only = request.args.get("audio") == "1"
    if not valid_url(url):
        return jsonify(error="Link tidak valid."), 400

    tmp = tempfile.mkdtemp(prefix="vid_")
    opts = {
        "quiet": True,
        "noplaylist": True,
        "outtmpl": os.path.join(tmp, "%(id)s.%(ext)s"),
        "format": "bestaudio[ext=m4a]/bestaudio" if audio_only else "best[ext=mp4]/best",
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            d = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(d)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error="Download gagal."), 422

    @after_this_request
    def cleanup(resp):
        shutil.rmtree(tmp, ignore_errors=True)
        return resp

    safe = re.sub(r"[^\w\- ]", "", d.get("title") or "video").strip()[:60] or "video"
    ext = os.path.splitext(path)[1]
    return send_file(path, as_attachment=True, download_name=f"{safe}{ext}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
