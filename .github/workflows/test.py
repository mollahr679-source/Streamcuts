import os
import sys
import json
import time
import shutil
import subprocess
import requests
from upstash_redis import Redis

def update_ui(redis, task_id, status_text, progress_val, extra_data=None):
    if not redis or not task_id:
        return
    try:
        key = f"task:{task_id}"
        payload = {
            "status": status_text,
            "progress": str(progress_val),
            "updated_at": str(int(time.time()))
        }
        if extra_data and isinstance(extra_data, dict):
            for k, v in extra_data.items():
                payload[k] = str(v) if v is not None else ""
        redis.hset(key, values=payload)
    except Exception as e:
        print(f"Redis UI update error: {e}")

def upload_to_gofile(file_path, token):
    if not os.path.exists(file_path):
        print("File not found for upload:", file_path)
        return None
    try:
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        server_res = requests.get("https://api.gofile.io/servers", headers=headers, timeout=30).json()
        if server_res.get("status") != "ok":
            print("Gofile server error:", server_res)
            return None

        servers = server_res["data"]["servers"]
        if not servers:
            return None
        server = servers[0]["name"]

        upload_url = f"https://{server}.gofile.io/uploadFile"
        with open(file_path, "rb") as f:
            files = {"file": f}
            data = {}
            if token:
                data["token"] = token
            res = requests.post(upload_url, files=files, data=data, timeout=600).json()

        if res.get("status") == "ok":
            return res["data"].get("downloadPage")
        else:
            print("Gofile upload failed:", res)
            return None
    except Exception as e:
        print("Gofile exception:", e)
        return None

def main():
    if len(sys.argv) < 5:
        print("Usage: python test.py <task_id> <stream_url> <drm_key> <title>")
        sys.exit(1)

    task_id = sys.argv[1]
    stream_url = sys.argv[2]
    drm_key = sys.argv[3]
    title = sys.argv[4]

    redis_url = os.environ.get("UPSTASH_REDIS_REST_URL", "")
    redis_token = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")
    gofile_token = os.environ.get("GOFILE_TOKEN", "")
    headers_raw = os.environ.get("N3U8_HEADERS", "{}")
    safe_hours_raw = os.environ.get("SAFE_TIME_HOURS", "5.75")

    try:
        safe_hours = float(safe_hours_raw)
    except Exception:
        safe_hours = 5.75

    max_seconds = int(safe_hours * 3600)

    redis = None
    if redis_url and redis_token:
        try:
            redis = Redis(url=redis_url, token=redis_token)
        except Exception as e:
            print("Redis init error:", e)

    try:
        headers_dict = json.loads(headers_raw) if headers_raw else {}
    except Exception:
        headers_dict = {}

    safe_title = "".join(c for c in title if c.isalnum() or c in (" ", "-", "_")).strip().replace(" ", "_")
    if not safe_title:
        safe_title = f"stream_{task_id}"

    out_dir = f"out_{task_id}"
    os.makedirs(out_dir, exist_ok=True)

    update_ui(redis, task_id, "Starting N_m3u8DL-RE...", 5)

    cmd = [
        "./N_m3u8DL-RE",
        stream_url,
        "--save-dir", out_dir,
        "--save-name", safe_title,
        "--live-record-limit", str(max_seconds),
        "--live-pipe-mux",
        "-M", "format=mp4"
    ]

    for k, v in headers_dict.items():
        cmd.extend(["-H", f"{k}: {v}"])

    if drm_key:
        cmd.extend(["--key", drm_key])

    print("Running command:", " ".join(cmd))
    start_time = time.time()

    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )

        for line in process.stdout:
            line = line.strip()
            if line:
                print(line)
                elapsed = time.time() - start_time
                pct = min(90, int((elapsed / max(1, max_seconds)) * 90) + 5)
                update_ui(redis, task_id, "Recording live stream...", pct)

        process.wait()
        print("N_m3u8DL-RE exit code:", process.returncode)

    except Exception as e:
        print("Recording error:", e)
        update_ui(redis, task_id, f"Error: {str(e)}", 0)

    recorded_files = []
    for root, _, files in os.walk(out_dir):
        for fn in files:
            if fn.lower().endswith((".mp4", ".mkv", ".ts")):
                recorded_files.append(os.path.join(root, fn))

    if not recorded_files:
        print("No recorded video file found.")
        update_ui(redis, task_id, "No video file produced", 0)
        shutil.rmtree(out_dir, ignore_errors=True)
        sys.exit(1)

    recorded_files.sort(key=lambda p: os.path.getsize(p), reverse=True)
    final_video = recorded_files[0]
    print("Final video:", final_video)

    update_ui(redis, task_id, "Uploading to Gofile...", 95)
    download_link = upload_to_gofile(final_video, gofile_token)

    if download_link:
        print("Uploaded successfully:", download_link)
        update_ui(redis, task_id, "Completed", 100, {"download_url": download_link})
    else:
        print("Upload failed.")
        update_ui(redis, task_id, "Upload failed", 95)

    shutil.rmtree(out_dir, ignore_errors=True)

if __name__ == "__main__":
    main()
