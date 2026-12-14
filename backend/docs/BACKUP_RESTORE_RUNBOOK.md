# Backup and restore runbook

## Purpose and deployment decisions

This runbook describes the minimum backup/restore procedure for the Okala database and recording/image assets. It is an operational template, not an installed backup system. No provider, bucket, schedule, backup credentials, retention lock, or restore destination is configured by the repository.

Before real candidate data is accepted, the deployment owner must choose and record:
- Recovery Point Objective (RPO) and Recovery Time Objective (RTO).
- Database backup frequency and retention.
- Recording/image backup frequency and retention.
- Encryption/key ownership and access-control model.
- Backup failure alerts and named restore-test owner.

Do not invent RPO/RTO values from the application code; they depend on business requirements and infrastructure.

## What must be backed up

1. PostgreSQL database, including schema, exam configuration, attempts, scores, HR decisions, and the database references to recordings/images.
2. Recording objects/files and resumable chunks.
3. Question and option image assets. These are exam-content assets and are intentionally retained by candidate-data retention cleanup.
4. Deployment configuration required to restore service, excluding secrets from source control. Store secrets in an approved secret manager and restore them separately.

A database backup without the corresponding media objects is incomplete. A media backup without the corresponding database snapshot can leave orphan objects or missing references.

## Local filesystem storage

When `STORAGE_BACKEND=local`, the deployment must back up both configured directories:

- `RECORDINGS_DIR`, including `.recording-chunks/`.
- `IMAGE_UPLOAD_DIR`.

Use a storage snapshot or a coordinated backup window so the database snapshot and both media roots represent a consistent point in time. For file-copy tools, quiesce candidate uploads and retention cleanup for the backup window, or use filesystem snapshots with application-consistent coordination. Do not copy only `*.webm`; in-progress chunk directories are part of recoverability.

Protect backup files with encryption at rest, restrictive access, integrity checks, and a retention schedule approved by the organization.

## S3-compatible storage

When `STORAGE_BACKEND=s3`:

- Back up both `recordings/` and `images/` object prefixes.
- Prefer provider-native replication or backup to a separate account/project and independent bucket. Keep the backup destination outside the application's deletion permissions.
- Use separate backup credentials. The Okala application identity must not be able to delete backup objects or change backup retention controls.
- Preserve object keys, content, metadata needed for integrity checks, and version history where the selected provider's backup mechanism supports it.
- Configure encryption, lifecycle, access logging, and alerting on the backup destination.
- Review the effect of the application retention policy: the application deliberately removes recording objects, chunks, and their prior versions when the 90-day deletion is applied. A backup copy must be independently protected from that deletion scope.
- Do not assume bucket versioning alone is a backup. A versioned source bucket can still be affected by privileged deletion, account loss, or provider failure.

S3-compatible providers differ in replication, versioning, Object Lock, and lifecycle behavior. Validate the selected provider's documented semantics before enabling any destructive retention workflow.

## PostgreSQL backup example

The following is a reference example for a PostgreSQL host. Replace connection details with the approved secret-manager integration; do not put passwords in shell history or committed scripts.

```bash
umask 077
pg_dump --format=custom --no-owner --file=/srv/okala-backups/okala-$(date -u +%Y%m%dT%H%M%SZ).dump "$PG_DUMP_URL"
sha256sum /srv/okala-backups/okala-*.dump
```

Use a standard libpq PostgreSQL connection string in `PG_DUMP_URL`; the application's SQLAlchemy URL scheme (`postgresql+asyncpg://`) is not a `pg_dump` connection string. Upload the dump and checksum manifest to the independent encrypted backup destination. Keep the database backup and corresponding media backup identified by the same backup-run ID or timestamp.

For an isolated restore, provision an empty restore database and use a standard libpq URL in `RESTORE_DATABASE_URL`:

```bash
pg_restore --exit-on-error --no-owner --dbname="$RESTORE_DATABASE_URL" /srv/okala-restore/okala-backup.dump
```

## Restore drill

Perform restore drills in an isolated environment, never over the production database or bucket.

1. Select one database backup and the corresponding media backup set.
2. Restore PostgreSQL into an isolated database using the organization's approved `pg_restore` procedure.
3. Restore local media roots to isolated directories, or restore/copy S3 objects to a separate test bucket with the original object keys.
4. Configure an isolated Backend instance to use only the restored database and restored media destination.
5. Run the read-only storage audit:

   ```bash
   cd /opt/okala/backend
   .venv/bin/python -m scripts.storage_audit --json
   ```

6. Require the audit to report no missing referenced recordings or images. Investigate orphan objects/files separately; do not delete them automatically during the drill.
7. Exercise authenticated HR playback, candidate recording retrieval where applicable, and question/option image display. Verify range seeking on video playback.
8. Compare selected recording/image checksums against the backup manifest and record the measured restore duration.
9. Keep the restore evidence, backup ID, database snapshot identifier, object snapshot identifier, audit report, and any exceptions.

Do not run retention cleanup with `--apply` against the restored environment until the restore audit and data reconciliation are complete.

## Recovery and rollback cautions

- A restored database and media set must be from the same recovery point. Mixing a newer database with an older object backup can produce missing files; mixing an older database with newer objects can produce orphans.
- Do not point a production deployment at a test bucket or test database during recovery.
- Do not enable object lifecycle deletion, Object Lock, or replication delete propagation until the provider-specific retention behavior has been reviewed.
- A successful `pg_dump` or object copy is not proof of recoverability. Only a completed isolated restore drill demonstrates that the procedure works.

## Current repository status

The repository provides storage audit tooling, a checksum-verified local-to-S3 migration utility, and systemd maintenance templates. It does **not** configure or execute production backups, provision a backup account/bucket, select a provider, or perform a restore drill. Those remain mandatory deployment gates.
