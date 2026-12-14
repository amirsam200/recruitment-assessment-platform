# Retention and storage maintenance runbook

## Scope and deletion policy

The retention job applies the approved DD-14 policy: candidate-linked recordings, chunks, answers, events, attempt-question snapshots, and transient candidate/contact metadata become eligible 90 days after the exam invitation link end time. The job preserves the attempt history, score/max score, anonymized candidate linkage, and latest HR decision.

**Question and option images are exam-content assets and are intentionally retained.** The retention job must not delete them.

The cleanup command is destructive only when `--apply` is supplied. The systemd service runs a dry-run preflight immediately before the apply invocation and writes both outputs to the system journal. This is not a substitute for an independent backup.

## Commands before enabling a schedule

Run these from the deployed Backend directory using the same environment file and service identity as the application:

```bash
cd /opt/okala/backend
.venv/bin/python -m scripts.run_retention_cleanup
.venv/bin/python -m scripts.storage_temp_cleanup --older-than-hours 24
.venv/bin/python -m scripts.storage_audit --json
```

The first two commands are read-only by default. Review the retention eligibility counts and stale-file manifest. The storage audit is read-only and returns a non-zero exit status if it finds consistency issues.

If the reports are understood and the retention policy has been legally approved, apply manually:

```bash
.venv/bin/python -m scripts.run_retention_cleanup --apply
.venv/bin/python -m scripts.storage_temp_cleanup --older-than-hours 24 --apply
```

Never use `--apply` as a diagnostic command. Do not run migration and retention concurrently.

## systemd installation

The repository includes reference units under `backend/deploy/systemd/`:

- `okala-retention-cleanup.timer`: daily 02:15
- `okala-storage-temp-cleanup.timer`: daily 02:45
- `okala-storage-audit.timer`: daily 03:15

The timers use `Persistent=true`; a missed run is attempted after the host returns. Times use the host's local systemd timezone. Adjust the schedule to the maintenance window before installation.

The unit files intentionally use example deployment paths and a dedicated `okala` service identity. Before enabling them:

1. Create a dedicated least-privilege OS account named `okala`, or edit `User` and `Group` in all three service files to match the Backend service identity.
2. Install the Backend release at `/opt/okala/backend`, including its virtual environment.
3. Create `/etc/okala/backend.env` containing the same database and storage settings used by the Backend. Restrict it to the service account (for example mode `0600`); never commit it.
4. Create the paths referenced by `ReadWritePaths` in the service files: `/srv/okala/storage/recordings` and `/srv/okala/tmp/recording-assembly`. Ensure they are writable by the selected service identity (for example, `chown -R okala:okala` on those directories). If your configured `RECORDINGS_DIR` or `S3_ASSEMBLY_TEMP_DIR` differs, update the corresponding service allow-list.
5. Install and enable the units:

```bash
sudo install -d -m 0750 /etc/okala
sudo install -m 0644 deploy/systemd/*.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now okala-retention-cleanup.timer
sudo systemctl enable --now okala-storage-temp-cleanup.timer
sudo systemctl enable --now okala-storage-audit.timer
```

6. Verify timers and first-run results:

```bash
systemctl list-timers --all 'okala-*'
systemctl status okala-retention-cleanup.timer okala-storage-temp-cleanup.timer okala-storage-audit.timer
journalctl -u okala-retention-cleanup.service --since today
journalctl -u okala-storage-temp-cleanup.service --since today
journalctl -u okala-storage-audit.service --since today
```

Enable the retention timer on **one designated scheduler host only** to avoid redundant concurrent retention runs. The storage-temp timer should run on every API host: local assembly temp files are instance-local, while stale S3 multipart aborts are bucket-wide and safe to retry if another instance has already aborted the upload. The storage audit may run on one designated host.

## Multi-instance and storage-backend notes

- With local filesystem storage, every API instance must share the same durable recording and image roots. The temp cleanup timer must run where the files live.
- With S3 storage, every API instance has its own `S3_ASSEMBLY_TEMP_DIR`; run temp cleanup on each API host. The same timer also inspects and aborts stale multipart uploads in the configured bucket.
- A `NoSuchUpload` response during multipart abort is treated as an idempotent success because another instance may have cleaned the same stale upload.
- The storage audit is a point-in-time consistency report. It does not prove backup recoverability or prevent concurrent writes during the audit.
- Do not delete local migration sources after S3 import until checksums, target-provider smoke tests, backup, restore, and browser playback have all passed.

## Monitoring and incident response

All service output is written to journald. A failed storage audit exits non-zero, and a failed timer service is visible through systemd status and the journal. Connect these failures to the deployment's existing log/alert platform; these unit files do not provision email, PagerDuty, or another alert destination.

Investigate before rerunning if:
- the retention service fails or its dry-run eligibility count changes unexpectedly;
- the storage audit reports missing referenced files/objects, orphan data, or stale artifacts;
- temp cleanup removes an unexpectedly large number of files/bytes;
- the S3 endpoint, credentials, bucket policy, or network is unavailable.

Do not manually delete files or objects to silence an audit finding. Preserve the report and reconcile the database/object state first.
