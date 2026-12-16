"""Spec 06: NFR-05 load test (20 attempts) and FR-23 / Spec 04 smoke scenarios.

Runs against the real local API (http://localhost:8000) and the Docker Postgres.
Prints no secrets and no link tokens (NFR-08). Writes a timestamped report under docs/load-test-results/.

    python scripts/load_test.py            # load test only
    python scripts/load_test.py --smoke    # + smoke 1, 3, 4
    python scripts/load_test.py --smoke --long   # + smoke 2 (waits 125 s)
"""
from __future__ import annotations

import argparse
import asyncio
import io
import platform
import statistics
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
# 127.0.0.1, not localhost: on Windows localhost tries ::1 first and uvicorn listens on IPv4 only,
# which adds ~3 s to every new connection and would distort the latency numbers.
ORIGIN = "http://127.0.0.1:8000"
BASE = ORIGIN + "/api/v1"
# The API intentionally rejects state-changing requests without a trusted browser
# origin. These local clients emulate requests made by the Okala frontend.
TEST_FRONTEND_ORIGIN = "http://localhost:3000"
CLIENT_HEADERS = {"Origin": TEST_FRONTEND_ORIGIN}
LOAD_CLIENTS = 20
SPREAD_SECONDS = 60  # NFR-05: all 20 start within one minute
QUESTIONS = 5
CHUNK = b"\x1a\x45\xdf\xa3" + bytes(2048)  # fake webm bytes (EBML magic + padding)


def consent_version() -> str:
    # Must match the server: its .env override, else the app default.
    return dotenv_values(ROOT / ".env").get("CONSENT_VERSION") or "v3"


def now() -> datetime:
    return datetime.now(timezone.utc)


def parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def error_code(response: httpx.Response) -> str | None:
    try:
        return response.json().get("error", {}).get("code")
    except Exception:
        return None


@dataclass
class Stats:
    ok: Counter = field(default_factory=Counter)
    fail: Counter = field(default_factory=Counter)
    errors: Counter = field(default_factory=Counter)  # (stage, http status, code)
    answer_ms: list[float] = field(default_factory=list)

    async def call(self, client: httpx.AsyncClient, method: str, url: str, stage: str,
                   expect: tuple[int, ...] = (200, 201), **kwargs) -> httpx.Response:
        started = time.perf_counter()
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            self.fail[stage] += 1
            self.errors[(stage, "network", type(exc).__name__)] += 1
            raise
        if stage == "answer":
            self.answer_ms.append((time.perf_counter() - started) * 1000)
        if response.status_code in expect:
            self.ok[stage] += 1
        else:
            self.fail[stage] += 1
            self.errors[(stage, response.status_code, error_code(response))] += 1
        return response


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


# --- HR setup ---

async def hr_login(client: httpx.AsyncClient) -> None:
    env = dotenv_values(ROOT / ".env")
    username = env.get("ADMIN_USERNAME") or "admin"
    password = env.get("ADMIN_PASSWORD")
    if not password:
        sys.exit("ADMIN_PASSWORD is missing in backend/.env")
    r = await client.post("/auth/login", json={"username": username, "password": password})
    if r.status_code != 200:
        sys.exit(f"HR login failed: HTTP {r.status_code} {error_code(r)}")


async def create_exam(client: httpx.AsyncClient, stamp: str) -> str:
    t = now()
    r = await client.post("/exams", json={
        "title": f"LoadTest {stamp}",
        "duration_minutes": 20,
        "link_start_at": (t - timedelta(minutes=5)).isoformat(),
        "link_end_at": (t + timedelta(hours=2)).isoformat(),
    })
    r.raise_for_status()
    exam_id = r.json()["id"]
    for i in range(QUESTIONS):
        r = await client.post(f"/exams/{exam_id}/questions", json={
            "text": f"LoadTest question {i + 1}",
            "score": "1",
            "options": [{"text": f"option {k + 1}", "display_order": k + 1} for k in range(4)],
            "correct_option_index": i % 4,
        })
        r.raise_for_status()
    (await client.post(f"/exams/{exam_id}/publish")).raise_for_status()
    return exam_id


async def create_links(client: httpx.AsyncClient, exam_id: str, stamp: str, count: int) -> list[tuple[str, str]]:
    """(token, email) pairs. Tokens stay in memory only."""
    links = []
    for i in range(count):
        email = f"load{i:02d}.{stamp}@example.com"
        r = await client.post(f"/exams/{exam_id}/candidates",
                              json={"first_name": "Load", "last_name": f"Test{i:02d}", "email": email})
        r.raise_for_status()
        r = await client.post(f"/exams/{exam_id}/candidates/{r.json()['id']}/link")
        r.raise_for_status()
        links.append((r.json()["url"].rstrip("/").rsplit("/", 1)[1], email))
    return links


# --- candidate steps ---

async def enter(stats: Stats, c: httpx.AsyncClient, token: str, email: str, prefix: str = "") -> dict:
    r = await stats.call(c, "GET", f"/candidate-links/{token}", prefix + "inspect")
    if not r.json().get("valid"):
        raise RuntimeError("link not valid")
    r = await stats.call(c, "POST", f"/candidate-links/{token}/verify", prefix + "verify", json={"email": email})
    r.raise_for_status()
    r = await stats.call(c, "POST", f"/candidate-links/{token}/consent", prefix + "consent",
                         json={"accepted": True, "consent_version": consent_version()})
    r.raise_for_status()
    r = await stats.call(c, "POST", f"/candidate-links/{token}/start", prefix + "start", json={
        "preflight": {"browser_supported": True, "camera_granted": True, "screen_granted": True}})
    r.raise_for_status()
    return r.json()


async def state(stats: Stats, c: httpx.AsyncClient, attempt_id: str, stage: str = "state",
                expect: tuple[int, ...] = (200,)) -> httpx.Response:
    return await stats.call(c, "GET", f"/candidate/attempts/{attempt_id}", stage, expect=expect)


async def answer_current(stats: Stats, c: httpx.AsyncClient, attempt_id: str, stage: str = "answer",
                         expect: tuple[int, ...] = (200,)) -> httpx.Response:
    s = (await state(stats, c, attempt_id)).json()
    q = s["current_question"]["question"]
    r = await stats.call(c, "PUT", f"/candidate/attempts/{attempt_id}/answers/{q['id']}", stage,
                         expect=expect, json={"option_id": q["options"][0]["id"]})
    if r.status_code == 200:
        # Saving no longer advances (FR-06/FR-19): move on explicitly.
        await stats.call(c, "POST", f"/candidate/attempts/{attempt_id}/next-question", stage + "-next")
    return r


async def recording_event(stats: Stats, c: httpx.AsyncClient, attempt_id: str, event_type: str) -> httpx.Response:
    return await stats.call(c, "POST", f"/candidate/attempts/{attempt_id}/recording-events", "recording-event",
                            json={"type": event_type})


async def load_client(stats: Stats, index: int, token: str, email: str, attempt_ids: list[str]) -> None:
    await asyncio.sleep(index * SPREAD_SECONDS / LOAD_CLIENTS)
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=CLIENT_HEADERS) as c:
        try:
            attempt = await enter(stats, c, token, email)
            attempt_ids.append(attempt["id"])
            recordings = []
            for kind in ("CAMERA", "SCREEN"):
                r = await stats.call(c, "POST", f"/candidate/attempts/{attempt['id']}/recordings/start",
                                     "recording-start", json={"type": kind})
                r.raise_for_status()
                recordings.append(r.json())
            for sequence in range(QUESTIONS):
                for rec in recordings:
                    upload = ORIGIN + urlsplit(rec["upload_url"]).path  # same API, IPv4
                    # Match the recording upload contract and make each chunk retry-safe.
                    await stats.call(c, "POST", upload, "upload",
                                     params={"sequence": sequence, "chunk_id": str(uuid.uuid4())},
                                     files={"file": ("chunk.webm", CHUNK, "video/webm")})
                await answer_current(stats, c, attempt["id"])
            for rec in recordings:
                await stats.call(c, "POST", f"/candidate/recordings/{rec['recording_id']}/complete",
                                 "recording-complete", json={})
            await stats.call(c, "POST", f"/candidate/attempts/{attempt['id']}/submit", "submit")
        except Exception as exc:  # counted in stats; keep the other clients running
            stats.errors[("client", "exception", type(exc).__name__)] += 1


# --- smoke scenarios ---

async def smoke_recovery(stats: Stats, token: str, email: str) -> list[Check]:
    """Smoke 1: FR-23 pause -> 409 RECORDING_PAUSED -> resume after ~5 s."""
    checks = []
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=CLIENT_HEADERS) as c:
        attempt = await enter(stats, c, token, email, "s1-")
        aid = attempt["id"]
        deadline_before = parse_time(attempt["deadline_at"])
        recordings = []
        for kind in ("CAMERA", "SCREEN"):
            r = await stats.call(
                c, "POST", f"/candidate/attempts/{aid}/recordings/start",
                "s1-recording-start", json={"type": kind},
            )
            r.raise_for_status()
            recordings.append(r.json())

        await recording_event(stats, c, aid, "CAMERA_INTERRUPTED")
        paused = (await state(stats, c, aid)).json()["attempt"]["paused_at"]
        checks.append(Check("S1 paused_at set after CAMERA_INTERRUPTED", paused is not None, f"paused_at={paused}"))
        r = await answer_current(stats, c, aid, "s1-answer-paused", expect=(409,))
        checks.append(Check("S1 answer while paused -> 409 RECORDING_PAUSED",
                            r.status_code == 409 and error_code(r) == "RECORDING_PAUSED",
                            f"HTTP {r.status_code} {error_code(r)}"))
        # The interrupted browser streams have ended. Close their segments and
        # start replacement camera + screen segments before declaring recovery.
        for rec in recordings:
            await stats.call(
                c, "POST", f"/candidate/recordings/{rec['recording_id']}/complete",
                "s1-interrupted-recording-complete", json={},
            )
        resumed_recordings = []
        for kind in ("CAMERA", "SCREEN"):
            r = await stats.call(
                c, "POST", f"/candidate/attempts/{aid}/recordings/start",
                "s1-resumed-recording-start", json={"type": kind},
            )
            r.raise_for_status()
            resumed_recordings.append(r.json())

        await asyncio.sleep(5)
        r = await recording_event(stats, c, aid, "RECORDING_RESUMED")
        gap_ms = r.json().get("duration_ms")
        checks.append(Check("S1 RecordingGap duration_ms ~5000 (server)",
                            gap_ms is not None and 4500 <= gap_ms <= 7000, f"duration_ms={gap_ms}"))
        s = (await state(stats, c, aid)).json()["attempt"]
        shift = (parse_time(s["deadline_at"]) - deadline_before).total_seconds()
        checks.append(Check("S1 paused_at null after resume", s["paused_at"] is None, f"paused_at={s['paused_at']}"))
        checks.append(Check("S1 deadline_at moved ~5 s", 4.5 <= shift <= 7.0, f"shift={shift:.3f}s"))
        r = await answer_current(stats, c, aid, "s1-answer-after-resume")
        checks.append(Check("S1 answer after resume -> 200", r.status_code == 200, f"HTTP {r.status_code}"))
        for rec in resumed_recordings:
            await stats.call(
                c, "POST", f"/candidate/recordings/{rec['recording_id']}/complete",
                "s1-recording-complete", json={},
            )
        await stats.call(c, "POST", f"/candidate/attempts/{aid}/submit", "s1-submit")
    return checks


async def smoke_unrecovered(stats: Stats, hr: httpx.AsyncClient, token: str, email: str) -> list[Check]:
    """Smoke 2: FR-23 no recovery; server marks Interrupted at paused_at + 120 s with no client requests."""
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=CLIENT_HEADERS) as c:
        attempt = await enter(stats, c, token, email, "s2-")
        aid = attempt["id"]
        await recording_event(stats, c, aid, "SCREEN_INTERRUPTED")
        await asyncio.sleep(125)  # client completely silent
        # Candidate state intentionally omits HR-only recording_status.
        # Read the finalized attempt through the HR detail contract instead.
        detail = await stats.call(hr, "GET", f"/hr/attempts/{aid}", "s2-hr-detail")
        detail.raise_for_status()
        s = detail.json()["attempt"]
    paused, finished = parse_time(s["paused_at"]), parse_time(s["finished_at"])
    diff = (finished - paused).total_seconds() if paused and finished else None
    return [
        Check("S2 status INTERRUPTED after 125 s silence", s["status"] == "INTERRUPTED", f"status={s['status']}"),
        Check("S2 finished_at = paused_at + 120 s", diff is not None and abs(diff - 120) < 1,
              f"finished_at - paused_at = {diff}s"),
        Check("S2 recording_status INCOMPLETE", s["recording_status"] == "INCOMPLETE",
              f"recording_status={s['recording_status']}"),
    ]


async def smoke_single_session(stats: Stats, hr: httpx.AsyncClient, token: str, email: str) -> list[Check]:
    """Smoke 3: Spec 04 one active session per link."""
    checks = []
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=CLIENT_HEADERS) as a, httpx.AsyncClient(base_url=BASE, timeout=30, headers=CLIENT_HEADERS) as b:
        attempt = await enter(stats, a, token, email, "s3a-")
        aid = attempt["id"]
        r = await stats.call(b, "POST", f"/candidate-links/{token}/verify", "s3b-verify-blocked",
                             expect=(409,), json={"email": email})
        checks.append(Check("S3 second session -> 409 CONCURRENT_SESSION",
                            r.status_code == 409 and error_code(r) == "CONCURRENT_SESSION",
                            f"HTTP {r.status_code} {error_code(r)}"))
        r = await answer_current(stats, a, aid, "s3a-answer")
        checks.append(Check("S3 first session still answers -> 200", r.status_code == 200, f"HTTP {r.status_code}"))
        await asyncio.sleep(35)
        r = await stats.call(b, "POST", f"/candidate-links/{token}/verify", "s3b-verify-reenter", json={"email": email})
        checks.append(Check("S3 after 35 s quiet, second session verify -> 200 (re-entry)",
                            r.status_code == 200, f"HTTP {r.status_code} {error_code(r)}"))
        r = await state(stats, a, aid, "s3a-state-replaced", expect=(401,))
        checks.append(Check("S3 old session -> 401 SESSION_REPLACED",
                            r.status_code == 401 and error_code(r) == "SESSION_REPLACED",
                            f"HTTP {r.status_code} {error_code(r)}"))
        r = await state(stats, b, aid, "s3b-state")
        deadline_kept = r.status_code == 200 and r.json()["attempt"]["deadline_at"] == attempt["deadline_at"]
        checks.append(Check("S3 re-entry keeps the deadline (DD-06)", deadline_kept, f"HTTP {r.status_code}"))
        await stats.call(b, "POST", f"/candidate/attempts/{aid}/submit", "s3b-submit")
    detail = (await hr.get(f"/hr/attempts/{aid}")).json()
    types = Counter(e["type"] for e in detail["events"])
    checks.append(Check("S3 events CONCURRENT_SESSION_BLOCKED and REENTERED stored",
                        types["CONCURRENT_SESSION_BLOCKED"] == 1 and types["REENTERED"] == 1, f"events={dict(types)}"))
    return checks


async def smoke_excel(hr: httpx.AsyncClient, exam_id: str, attempts: int) -> list[Check]:
    """Smoke 4: Excel rows = attempts."""
    r = await hr.get("/hr/reports/excel", params={"exam_id": exam_id})
    if r.status_code != 200:
        return [Check("S4 Excel download", False, f"HTTP {r.status_code} {error_code(r)}")]
    sheet = load_workbook(io.BytesIO(r.content)).active
    rows = sheet.max_row - 1
    return [Check("S4 Excel rows = attempts", rows == attempts, f"rows={rows}, attempts={attempts}")]


# --- report ---

def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, round(p / 100 * len(ordered) + 0.5) - 1))
    return ordered[k]


def write_report(path: Path, meta: dict, stats: Stats, checks: list[Check]) -> None:
    lines = [
        "# نتیجه‌ی تست بار و smoke (Spec 06)",
        "",
        "این فایل را `scripts/load_test.py` از اجرای واقعی نوشته است؛ عددها دستی وارد نشده‌اند.",
        "",
        "## محیط",
        f"- تاریخ اجرا (UTC): {meta['started']} تا {meta['finished']}",
        f"- API: `{BASE}` (uvicorn محلی، یک worker) + PostgreSQL 16 در Docker",
        f"- سیستم: {platform.system()} {platform.release()}، Python {platform.python_version()}",
        f"- دستور: `python scripts/load_test.py {meta['args']}`",
        f"- آزمون: `LoadTest {meta['stamp']}` (exam_id `{meta['exam_id']}`)، {QUESTIONS} سؤال، "
        f"{LOAD_CLIENTS} کلاینت با شروع پخش‌شده در {SPREAD_SECONDS} ثانیه",
        "",
        "## مرحله‌ها (موفق / ناموفق)",
        "",
        "| مرحله | موفق | ناموفق |",
        "|---|---|---|",
    ]
    for stage in sorted(set(stats.ok) | set(stats.fail)):
        lines.append(f"| {stage} | {stats.ok[stage]} | {stats.fail[stage]} |")
    lines += ["", "## زمان `PUT answers` در بار (میلی‌ثانیه)", ""]
    if meta["load_answer_ms"]:
        v = meta["load_answer_ms"]
        lines.append(f"- تعداد: {len(v)}، p50: {percentile(v, 50):.1f}، p95: {percentile(v, 95):.1f}، "
                     f"max: {max(v):.1f}، میانگین: {statistics.mean(v):.1f}")
    else:
        lines.append("- اندازه‌گیری‌ای ثبت نشد.")
    lines += ["", "## خطاها (مرحله، HTTP، کد)", ""]
    unexpected = [(k, n) for k, n in stats.errors.items()]
    lines += [f"- {k}: {n}" for k, n in sorted(unexpected, key=str)] or ["- هیچ خطای ناخواسته‌ای نبود."]
    lines += ["", "## معیارها", "", "| معیار | نتیجه | جزئیات |", "|---|---|---|"]
    for c in checks:
        lines.append(f"| {c.name} | {'PASS' if c.passed else 'FAIL'} | {c.detail} |")
    lines += ["", f"**جمع:** {sum(c.passed for c in checks)}/{len(checks)} پاس.", ""]
    path.write_bytes("\r\n".join(lines).encode("utf-8"))


async def main(args: argparse.Namespace) -> int:
    started = now()
    stamp = started.strftime("%Y%m%d-%H%M%S")
    stats = Stats()
    checks: list[Check] = []
    async with httpx.AsyncClient(base_url=BASE, timeout=60, headers=CLIENT_HEADERS) as hr:
        await hr_login(hr)
        exam_id = await create_exam(hr, stamp)
        smoke_links = (3 if args.long else 2) if args.smoke else 0
        links = await create_links(hr, exam_id, stamp, LOAD_CLIENTS + smoke_links)
        print(f"exam LoadTest {stamp} ready: {len(links)} links")

        # Load: 20 independent clients, starts spread over 60 s
        load_ids: list[str] = []
        t0 = time.perf_counter()
        await asyncio.gather(*(load_client(stats, i, *links[i], load_ids) for i in range(LOAD_CLIENTS)))
        load_seconds = time.perf_counter() - t0
        load_answer_ms = list(stats.answer_ms)
        print(f"load phase done in {load_seconds:.1f}s")

        listed_items = (await hr.get("/hr/attempts", params={"exam_id": exam_id})).json()
        # The current API wraps each attempt with its candidate:
        # {"attempt": AttemptOut, "candidate": CandidateOut}.
        listed = {item["attempt"]["id"]: item["attempt"] for item in listed_items}
        saved = 0
        for aid in load_ids:
            detail = (await hr.get(f"/hr/attempts/{aid}")).json()
            saved += len(detail["answers"]) == QUESTIONS
        checks.append(Check("AC1 load attempts with all answers saved (NFR-05)",
                            saved == LOAD_CLIENTS, f"{saved}/{LOAD_CLIENTS} (started: {len(load_ids)})"))
        submitted = sum(listed[a]["status"] == "SUBMITTED" for a in load_ids if a in listed)
        checks.append(Check("Load attempts Submitted", submitted == LOAD_CLIENTS, f"{submitted}/{LOAD_CLIENTS}"))
        explicit = Counter(listed[a]["recording_status"] for a in load_ids if a in listed)
        upload_errors = sum(n for (stage, *_), n in stats.errors.items() if stage == "upload")
        checks.append(Check("AC2 all load recordings COMPLETE with zero upload errors",
                            explicit["COMPLETE"] == LOAD_CLIENTS and upload_errors == 0,
                            f"{dict(explicit)}, upload errors={upload_errors}"))

        if args.smoke:
            extra = links[LOAD_CLIENTS:]
            jobs = [smoke_recovery(stats, *extra[0]), smoke_single_session(stats, hr, *extra[1])]
            if args.long:
                jobs.append(smoke_unrecovered(stats, hr, *extra[2]))
            for result in await asyncio.gather(*jobs):
                checks += result
            total = len((await hr.get("/hr/attempts", params={"exam_id": exam_id})).json())
            checks += await smoke_excel(hr, exam_id, total)

        r = await hr.post(f"/exams/{exam_id}/cancel")
        print(f"cancel LoadTest exam: HTTP {r.status_code} {error_code(r) or ''}".strip())

    meta = {"started": started.strftime("%Y-%m-%d %H:%M:%S"), "finished": now().strftime("%Y-%m-%d %H:%M:%S"),
            "stamp": stamp, "exam_id": exam_id, "args": " ".join(sys.argv[1:]), "load_answer_ms": load_answer_ms}
    report_dir = ROOT / "docs" / "load-test-results"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"load-test-{stamp}.md"
    write_report(report_path, meta, stats, checks)
    print(f"report: {report_path.relative_to(ROOT)}")
    for c in checks:
        print(f"{'PASS' if c.passed else 'FAIL'}  {c.name}  ({c.detail})")
    if load_answer_ms:
        print(f"PUT answers ms: p50={percentile(load_answer_ms, 50):.1f} p95={percentile(load_answer_ms, 95):.1f} "
              f"max={max(load_answer_ms):.1f}")
    print(f"errors: {dict(stats.errors) or 'none'}")
    return 0 if all(c.passed for c in checks) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--smoke", action="store_true", help="run smoke scenarios 1, 3, 4")
    parser.add_argument("--long", action="store_true", help="also run smoke 2 (125 s wait)")
    sys.exit(asyncio.run(main(parser.parse_args())))
