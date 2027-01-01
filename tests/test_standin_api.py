import json
from contextlib import nullcontext
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scheduler.main import send_jobs, take_new_jobs
from standins.api import make_server, safe_name
from standins.worker import work_once


@pytest.fixture
def api(db, make_queue, tmp_path):
    """Starts the API on a free port. call(method, path, body) talks to it."""
    intake = make_queue()
    server = make_server(intake, lambda: nullcontext(db), tmp_path, port=0)
    Thread(target=server.serve_forever, daemon=True).start()

    def call(method, path, body=b""):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        url = f"http://127.0.0.1:{server.server_port}{path}"
        try:
            with urlopen(Request(url, data=data or None, method=method)) as answer:
                content, code = answer.read(), answer.status
                is_json = answer.headers["Content-Type"] == "application/json"
        except HTTPError as problem:
            return problem.code, None
        return code, json.loads(content) if is_json else content

    call.intake = intake
    yield call
    server.shutdown()
    server.server_close()


NEW_JOB = {"filename": "red shoe.jpg", "job_type": "photo_resize", "priority": "high"}


def test_file_goes_through_the_whole_system(api, db, make_queue):
    dispatch = make_queue()
    code, job = api("POST", "/jobs", NEW_JOB)
    assert code == 201
    assert api("PUT", job["upload_url"], b"picture")[0] == 200
    assert api("POST", f"/jobs/{job['job_id']}/confirm")[0] == 202
    assert api("GET", f"/jobs/{job['job_id']}")[1]["status"] == "QUEUED"

    take_new_jobs(api.intake, db)
    send_jobs(dispatch, db, "adaptive", workers=1)
    assert api("GET", f"/jobs/{job['job_id']}")[1]["status"] == "DISPATCHED"
    work_once(dispatch, db, wait=0, seconds=0)

    done = api("GET", f"/jobs/{job['job_id']}")[1]
    assert done["status"] == "COMPLETED"
    assert api("GET", done["download_url"]) == (200, b"picture")


def test_cannot_confirm_without_a_file(api):
    job = api("POST", "/jobs", NEW_JOB)[1]
    assert api("POST", f"/jobs/{job['job_id']}/confirm")[0] == 409
    assert api.intake.receive() == []


@pytest.mark.parametrize("change", [{"priority": "now"}, {"job_type": "x"}, {"filename": 5}])
def test_wrong_input_is_refused(api, change):
    assert api("POST", "/jobs", NEW_JOB | change)[0] == 400


def test_unknown_job(api):
    assert api("GET", "/jobs/not-an-id")[0] == 404
    assert api("PUT", "/files/not-an-id/x.jpg", b"x")[0] == 404


@pytest.mark.parametrize("name", ["../../secret.txt", "..\\..\\secret.txt", "C:\\secret.txt"])
def test_file_names_cannot_leave_their_folder(name):
    assert safe_name(name) == "secret.txt"
