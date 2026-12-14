# Attempt deadline expiry runbook

## Purpose

The API enforces the server-side deadline on candidate actions. This scheduled job additionally finalizes attempts when the candidate is offline, so HR status, dashboard counts and status filters do not depend on the next browser request.

The same job finalizes an attempt as `INTERRUPTED` when its server-recorded camera/screen pause exceeds the 120-second recovery window. A normal elapsed deadline becomes `TIMED_OUT`.

The job does not decide hiring outcomes. It only finalizes attempt state and score using the existing backend rules.

## Commands

Run from the deployed Backend directory with the same environment and service identity as the API:

```bash
cd /opt/okala/backend
.venv/bin/python -m scripts.expire_due_attempts
```

The default is a read-only dry run. It reports due attempt IDs and count without changing rows.

Apply due transitions explicitly:

```bash
.venv/bin/python -m scripts.expire_due_attempts --apply
```

The apply path locks and rechecks each attempt before finalization. It is safe to retry; already-terminal attempts are not changed.

## systemd installation

Reference units:

- `backend/deploy/systemd/okala-attempt-expiry.service`
- `backend/deploy/systemd/okala-attempt-expiry.timer`

The timer runs approximately once per minute. Configure the service account, Backend path and environment file to match the actual deployment before enabling it.

```bash
sudo cp deploy/systemd/okala-attempt-expiry.service /etc/systemd/system/
sudo cp deploy/systemd/okala-attempt-expiry.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now okala-attempt-expiry.timer
systemctl list-timers okala-attempt-expiry.timer
```

## Operations and monitoring

- Run the dry-run command before enabling the timer and review the due count.
- Monitor `okala-attempt-expiry.service` in the system journal.
- Alert if the service fails or has not completed successfully within the expected interval.
- Monitor counts of due attempts and state transitions; unexpected sustained growth may indicate database or scheduler failure.
- Keep one designated scheduler host unless the deployment has verified its database locking and monitoring behavior across multiple hosts.
- Candidate APIs continue to enforce deadlines even if the scheduler is temporarily unavailable; the job is for timely state finalization and HR visibility, not the security boundary.
- On non-systemd deployments, schedule the same `--apply` command with the platform's approved scheduler at approximately one-minute intervals.

## Validation

After enabling in a staging environment:

1. Create an attempt with a short server deadline and leave the candidate offline.
2. Confirm it becomes `TIMED_OUT` after the next scheduler run and receives a final score.
3. Create an attempt and leave recording paused beyond 120 seconds.
4. Confirm it becomes `INTERRUPTED`, retains saved answers and is marked with incomplete recording status.
5. Confirm HR status filters and dashboard counts reflect the terminal states.
6. Confirm no decision is created automatically.

This runbook and systemd templates do not mean the timer is installed or active in any target environment.
