"""Pretends to be the API, and shows the upload page.

Run from the project folder:  python -m standins.api
Then open http://127.0.0.1:8000

Siddhu's real API replaces this. It keeps files in the folder local-files/
instead of S3. The stand-in worker does not change files, so "Download" gives
back the original file.
"""

import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote
from uuid import UUID

from shared.database import connect, create_tables
from shared.queues import Queue, connect_sqs
from standins.producer import make_message

PROJECT = Path(__file__).resolve().parent.parent
LARGEST_FILE = 50 * 1024 * 1024
JOB_TYPES = {"photo_resize", "invoice_ocr", "video_compress"}
PRIORITIES = {"high", "medium", "low"}


def safe_name(filename):
    """Remove folders and unusual characters, so a file stays in its folder."""
    name = re.split(r"[/\\]", filename)[-1]
    return re.sub(r"[^\w.\- ]", "_", name).strip(". ")[-100:] or "file"


class Handler(SimpleHTTPRequestHandler):
    # Set here, because some Windows computers have wrong settings for these.
    extensions_map = {
        ".html": "text/html",
        ".css": "text/css",
        ".js": "text/javascript",
        "": "application/octet-stream",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PROJECT / "web"), **kwargs)

    def log_message(self, *args):
        pass  # keep the terminal quiet

    def answer(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def read_body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def find_job(self, job_id):
        """The message we created for this job, or None."""
        return self.server.created.get(job_id)

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        if parts == ["jobs"]:
            return self.create_job()
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "confirm":
            return self.confirm_job(parts[1])
        return self.answer(404, {"error": "not found"})

    def create_job(self):
        try:
            body = json.loads(self.read_body())
            filename = safe_name(body["filename"])
            job_type, priority = body["job_type"], body["priority"]
            if job_type not in JOB_TYPES or priority not in PRIORITIES:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.answer(400, {"error": "filename, job_type or priority is wrong"})
        message = make_message(job_type, priority)
        job_id = message["job_id"]
        message["payload"] = {"input_key": f"uploads/{job_id}/{filename}"}
        self.server.created[job_id] = message
        return self.answer(
            201, {"job_id": job_id, "upload_url": f"/files/{job_id}/{quote(filename)}"}
        )

    def do_PUT(self):
        parts = self.path.strip("/").split("/")
        message = self.find_job(parts[1]) if len(parts) == 3 else None
        if parts[0] != "files" or message is None:
            return self.answer(404, {"error": "not found"})
        if int(self.headers.get("Content-Length") or 0) > LARGEST_FILE:
            self.close_connection = True
            return self.answer(413, {"error": "the file is larger than 50 MB"})
        file = self.server.files / message["payload"]["input_key"]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(self.read_body())
        return self.answer(200, {})

    def confirm_job(self, job_id):
        message = self.find_job(job_id)
        if message is None:
            return self.answer(404, {"error": "not found"})
        if not (self.server.files / message["payload"]["input_key"]).is_file():
            return self.answer(409, {"error": "the file is not uploaded yet"})
        self.server.intake.send(message)
        print(f"sent {job_id[:8]}  {message['priority']:<6} {message['job_type']}", flush=True)
        return self.answer(202, {"job_id": job_id, "status": "QUEUED"})

    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts[0] == "jobs" and len(parts) == 2:
            return self.show_job(parts[1])
        if parts[0] == "files" and len(parts) == 3:
            return self.download(parts[1], safe_name(unquote(parts[2])))
        return super().do_GET()  # the upload page itself

    def show_job(self, job_id):
        try:
            UUID(job_id)
        except ValueError:
            return self.answer(404, {"error": "not found"})
        with self.server.connect() as connection:
            job = connection.execute(
                "SELECT status, payload, error FROM jobs WHERE job_id = %s", (job_id,)
            ).fetchone()
        if job is None:
            if self.find_job(job_id) is None:
                return self.answer(404, {"error": "not found"})
            # The scheduler has not read the message yet.
            job = {"status": "QUEUED", "payload": None, "error": None}
        link = None
        if job["status"] == "COMPLETED":
            filename = job["payload"]["input_key"].split("/")[-1]
            link = f"/files/{job_id}/{quote(filename)}"
        return self.answer(
            200,
            {
                "job_id": job_id,
                "status": job["status"],
                "download_url": link,
                "error": job["error"],
            },
        )

    def download(self, job_id, filename):
        try:
            file = self.server.files / "uploads" / str(UUID(job_id)) / filename
            data = file.read_bytes()
        except (ValueError, OSError):
            return self.answer(404, {"error": "not found"})
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"
        )
        self.end_headers()
        self.wfile.write(data)
        return None


def make_server(intake, connect_database, files, port=8000):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.intake, server.connect, server.files = intake, connect_database, Path(files)
    server.created = {}
    return server


def main():
    with connect() as connection:
        create_tables(connection)
    server = make_server(Queue(connect_sqs(), "intake"), connect, PROJECT / "local-files")
    print("upload page: http://127.0.0.1:8000", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("API stopped")
