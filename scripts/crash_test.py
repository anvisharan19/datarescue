"""Kills the real worker during an import, restarts it, and checks nothing was lost or doubled.

Needs the system running (docker compose up -d --wait) and only standard Python.
"""

import argparse
import csv
import io
import json
import random
import subprocess
import time
import urllib.request
import uuid

URL = "http://localhost:8110"


def call(path, body=None, kind="application/json"):
    data = body if isinstance(body, bytes | None) else json.dumps(body).encode()
    req = urllib.request.Request(URL + path, data, {"Content-Type": kind})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def make_file(n):
    r, out = random.Random(3), io.StringIO()
    w = csv.writer(out)
    w.writerow(["Name", "Phone", "DOB", "Area", "Pin"])
    first, last = "Asha Ravi Meena Karan Divya Imran Neha Joseph".split(), "Rao Iyer Khan Gupta Nair Das".split()
    while n > 0:
        phone = f"9{r.randrange(10**9):09d}"
        born = f"{r.randrange(13, 28)}/0{r.randrange(1, 9)}/{r.randrange(1950, 2010)}"
        row = [f"{r.choice(first)} {r.choice(last)}", phone, born, "Adyar", str(r.randrange(600001, 600119))]
        w.writerow(row)
        n -= 1
        if n and r.random() < 0.3:
            w.writerow([row[0].upper(), f"+91 {phone}", *row[2:]])
            n -= 1
    return out.getvalue().encode()


def upload(data):
    edge = uuid.uuid4().hex
    head = f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="crash.csv"\r\n\r\n'
    made = call(
        "/api/imports", head.encode() + data + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"
    )
    mapping = {f: v["column"] for f, v in made["suggested_mapping"].items()}
    call(f"/api/imports/{made['id']}/start", {"mapping": mapping})
    return f"/api/imports/{made['id']}"


def wait(url, *statuses, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        state = call(url)
        if state["status"] in statuses:
            return state
        time.sleep(0.05)
    raise SystemExit(f"timed out waiting for {statuses}: {state['status']}")


def compose(*args):
    subprocess.run(["docker", "compose", *args], check=True, capture_output=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--rows", type=int, default=20000)
    data = make_file(a.parse_args().rows)
    t = time.time()
    calm = wait(upload(data), "ready", "failed")
    print(f"without a crash: {calm['status']} in {time.time() - t:.1f}s, {calm['report']}")
    url = upload(data)
    wait(url, "processing")
    compose("kill", "-s", "SIGKILL", "worker")
    stuck = call(url)
    assert stuck["status"] == "processing", "the worker finished before it was killed; use more rows"
    compose("up", "-d", "worker")
    after = wait(url, "ready", "failed")
    assert after["attempts"] == 2 and after["report"] == calm["report"], after
    print(f"killed during attempt 1, finished on attempt {after['attempts']}, identical result")
