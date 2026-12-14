# Storage operations and integrity

## Current storage contract

The current MVP uses local filesystem storage:

- Recording segments and resumable chunks: `RECORDINGS_DIR`
- Question and option images: `IMAGE_UPLOAD_DIR`
- Recording metadata: `recordings.storage_key` is a relative filename beneath the recording root.
- Question/option metadata: `image_url` stores the application-relative `/uploads/{filename}` reference.

Relative paths are resolved against the backend checkout, not the process working directory. In production, both storage directories must be explicitly configured as absolute paths. If multiple API instances use the same database, both directories must resolve to the same shared storage locations on every instance.

Example:

```dotenv
APP_ENV=production
RECORDINGS_DIR=/srv/okala/storage/recordings
IMAGE_UPLOAD_DIR=/srv/okala/storage/uploads
```

On Windows, use absolute paths such as `C:/okala/shared/recordings` and `C:/okala/shared/uploads`.

## Read-only integrity audit

From the backend directory:

```powershell
.\.venv\Scripts\python.exe -m scripts.storage_audit
.\.venv\Scripts\python.exe -m scripts.storage_audit --json
```

The audit is read-only. It checks:

- recording rows with missing files or storage keys;
- invalid recording keys and unreferenced final WebM files;
- orphan/stale chunk directories;
- abandoned temporary upload/assembly files older than 24 hours;
- question and option image references with missing files;
- invalid image references and image files with no database reference.

Exit code 1 means the report found at least one integrity issue. Review the report before changing or deleting any file. Unreferenced images may still be intentionally retained exam assets, so do not bulk-delete them.

## Abandoned recording temporary files

The recording writer uses temporary files prefixed with `.upload-`, `.claim-`, and `.recording-`. A process crash can leave these behind. Stable per-sequence `NNNNNNNNNN.claim` files are not temporary and are not eligible for stale-temp cleanup.

The cleanup command is dry-run by default:

```powershell
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files --json
```

Only after reviewing the listed files, apply cleanup explicitly:

```powershell
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files --apply
```

The command deletes only known temporary filename patterns older than 24 hours. Fresh files are retained to avoid interfering with active uploads or assembly. It never deletes final WebM files, stable sequence claims, question images, or option images.

This command is not a scheduler. Production operations must run it under a controlled service identity with logs, monitoring, and failure alerts. The 24-hour threshold should be reviewed against the actual maximum recording/assembly duration before automation is enabled.

## Backup and restore

A database backup alone is insufficient. The database contains references and metadata, while recordings and images are separate files. Production backups must cover:

1. PostgreSQL database;
2. recording storage;
3. image storage.

Coordinate backup consistency and retention with the data policy. Before production use, perform a restore test into an isolated environment, then run the read-only storage audit against the restored database and files. Do not run destructive retention or cleanup against production as part of a restore test.

## Multi-instance deployment

Local per-container filesystems are not shared storage. If multiple API instances serve the same database, use one of:

- a properly managed shared persistent filesystem mounted consistently on all instances; or
- a private S3-compatible object store behind a storage adapter.

The current implementation is still filesystem-specific. This PR hardens local storage paths and integrity tooling; it does not implement S3, shared storage, signed image URLs, direct browser-to-object-store uploads, or object-store retention.

## Image access

Images are currently served through `GET /uploads/{filename}` using the configured storage adapter. The current LocalFilesystemStorage adapter returns a local file response; a future object-store adapter can return a short-lived signed redirect without changing the image URL contract. Filenames are random UUID-based names, but possession of a URL is sufficient to retrieve the image. Treat these URLs as accessible to anyone who obtains them. Private access still requires an authorization policy and must be implemented before storing confidential exam content.

## Operational limitations

- No daily retention scheduler is installed by this change.
- No backup provider or restore workflow is configured by this change.
- No disk capacity alerting or object-store integration is configured by this change.
- The storage audit is a point-in-time consistency check; it does not prove backup recoverability or prevent concurrent writes during the audit.
