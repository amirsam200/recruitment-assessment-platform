# Storage operations and integrity

Operational scheduling and systemd installation are documented in [RETENTION_RUNBOOK.md](RETENTION_RUNBOOK.md). Database/media backup and isolated restore procedures are documented in [BACKUP_RESTORE_RUNBOOK.md](BACKUP_RESTORE_RUNBOOK.md).

## Storage backends

The application uses the `StorageBackend` contract in `app/services/storage.py`.

- `STORAGE_BACKEND=local` (default): `LocalFilesystemStorage`
- `STORAGE_BACKEND=s3`: `S3CompatibleStorage`, implemented with boto3 and compatible with AWS S3 and providers implementing the S3 API.

The application currently does not choose a provider, create a bucket, configure credentials, or migrate existing files. The S3 adapter is implemented and testable, but it is not operational until a private bucket, endpoint, credentials/IAM policy, network reachability, backup policy, and lifecycle rules are configured.

## Local filesystem configuration

- Recording segments and resumable chunks: `RECORDINGS_DIR`
- Question and option images: `IMAGE_UPLOAD_DIR`
- Recording metadata: `recordings.storage_key` is a relative filename beneath the recording root.
- Question/option metadata: `image_url` stores the application-relative `/uploads/{filename}` reference.

Relative paths are resolved against the backend checkout, not the process working directory. In production with `STORAGE_BACKEND=local`, both storage directories must be explicitly configured as absolute paths. If multiple API instances use the same database, both directories must resolve to the same shared storage locations on every instance.

Example:

```dotenv
APP_ENV=production
STORAGE_BACKEND=local
RECORDINGS_DIR=/srv/okala/storage/recordings
IMAGE_UPLOAD_DIR=/srv/okala/storage/uploads
```

On Windows, use absolute paths such as `C:/okala/shared/recordings` and `C:/okala/shared/uploads`.

## S3-compatible configuration

Provision a private bucket out-of-band. The adapter does not create buckets and never sets public ACLs.

Example:

```dotenv
APP_ENV=production
STORAGE_BACKEND=s3
S3_BUCKET=okala-private
S3_REGION=us-east-1
# Leave empty for AWS S3. For MinIO or another provider, use its HTTPS endpoint.
S3_ENDPOINT_URL=https://objects.example.com
S3_ADDRESSING_STYLE=path
# Prefer workload IAM/role credentials on AWS. For MinIO, set both values.
S3_ACCESS_KEY_ID=
S3_SECRET_ACCESS_KEY=
S3_SESSION_TOKEN=
S3_RECORDING_URL_TTL_SECONDS=3600
S3_IMAGE_URL_TTL_SECONDS=300
S3_ASSEMBLY_TEMP_DIR=/srv/okala/tmp/recording-assembly
```

When using AWS, prefer an instance/task role instead of static credentials. For MinIO or another S3-compatible service, set the access key and secret together. Never commit credentials to Git or put them in a frontend environment variable.

The endpoint must be reachable by the user's browser as well as by the Backend. Playback and image requests redirect the browser to short-lived signed URLs; an internal-only endpoint will not work for candidates or HR unless it is exposed through a browser-reachable HTTPS gateway.

Production validation requires an S3 bucket, HTTPS for a custom endpoint, a supported addressing style, paired static credentials (or role credentials), bounded signed-URL lifetimes, and an explicitly configured absolute `S3_ASSEMBLY_TEMP_DIR`. Local recording/image path settings are not required when S3 is selected.

### Object key layout

```text
recordings/{recording-storage-key}
recordings/.recording-chunks/{recording-id}/{sequence}-{chunk-id}.part
recordings/.recording-chunks/{recording-id}/{sequence}.claim
images/{image-filename}
```

The existing database values remain unchanged: recording storage keys remain filenames, and image URLs remain `/uploads/{filename}`.

### Chunk integrity and assembly

- Each browser MediaRecorder chunk is stored as its own object, not as an S3 multipart part.
- Sequence claims and chunk objects use conditional `If-None-Match: *` writes to prevent silent overwrites.
- Exact retries are idempotent; reusing a sequence or chunk ID with different content is rejected.
- Final assembly downloads ordered chunks through a bounded streaming loop into a temporary file, then uploads the completed WebM with the SDK transfer manager.
- The temporary assembly file uses `S3_ASSEMBLY_TEMP_DIR`. Production must explicitly configure this as an absolute, protected, writable temp volume with capacity for concurrent segment assembly (up to the configured per-segment limit per simultaneous assembly), and monitor free space. The file is removed in a `finally` block after upload completes or fails. Each API instance has its own temp directory; run the stale-temp cleanup on every instance.
- This avoids treating small browser chunks as multipart parts, which would conflict with S3's multipart minimum-part-size rules.
- Incomplete multipart uploads created during final-file upload can be inspected and aborted by the cleanup command. Also configure a bucket lifecycle rule to abort incomplete multipart uploads after one day as a backstop.

### Signed delivery and privacy

- HR recording authorization and attempt ownership are checked before the Backend returns a 307 redirect to a signed recording URL. Default lifetime: one hour.
- Image delivery uses a signed URL with a default five-minute lifetime. The application route remains publicly retrievable by URL, matching the prior StaticFiles behavior; it does not add HR/candidate authorization.
- The bucket must remain private with public access blocked. Possession of a signed URL grants access until expiry.
- Configure bucket CORS for the exact HR/Candidate frontend HTTPS origins. Allow `GET` and `HEAD`, allow the `Range` request header, and expose at least `Accept-Ranges`, `Content-Range`, `Content-Length`, and `ETag` so browser video seeking works after the signed redirect.
- Do not use a private/internal endpoint in `S3_ENDPOINT_URL` unless the browser can resolve and reach it.
- Do not enable Object Lock with a retention period that prevents the application's approved deletion policy.

### IAM permissions

The Backend identity needs the minimum actions for the configured bucket and its objects:

- `s3:ListBucket`
- `s3:ListBucketVersions`
- `s3:ListBucketMultipartUploads`
- `s3:GetObject`
- `s3:PutObject`
- `s3:DeleteObject`
- `s3:DeleteObjectVersion`
- `s3:AbortMultipartUpload`
- `s3:ListMultipartUploadParts`

Restrict the resource scope to the one bucket and its object ARNs. If server-side encryption uses a customer-managed KMS key, add only the required KMS permissions for that key. Use TLS and the provider's default or approved at-rest encryption.

## Read-only integrity audit

From the backend directory:

```powershell
.\.venv\Scripts\python.exe -m scripts.storage_audit
.\.venv\Scripts\python.exe -m scripts.storage_audit --json
```

The audit dispatches through the configured adapter and is read-only. It checks:

- recording rows with missing files or storage keys;
- invalid recording keys and unreferenced final WebM objects/files;
- orphan/stale chunk directories or prefixes, plus hidden orphaned noncurrent recording versions in versioned buckets;
- question and option image references with missing files;
- invalid image references and image objects/files with no database reference.

Exit code 1 means the report found at least one integrity issue. Review the report before changing or deleting any object. Unreferenced images may still be intentionally retained exam assets, so do not bulk-delete them.

## Abandoned temporary files and incomplete multipart uploads

The cleanup command is dry-run by default:

```powershell
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files --json
```

For local storage, it identifies temporary files prefixed with `.upload-`, `.claim-`, and `.recording-` older than 24 hours. Stable per-sequence `NNNNNNNNNN.claim` files are not temporary and are never eligible.

For S3 storage, it identifies abandoned local assembly temp files under `S3_ASSEMBLY_TEMP_DIR` and incomplete multipart uploads under the `recordings/` prefix older than 24 hours.

After reviewing the preview, apply cleanup explicitly:

```powershell
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files --apply
```

The command deletes only eligible local temporary files or aborts only eligible incomplete multipart uploads. It never deletes final WebM files, stable sequence claims, question images, or option images.

The CLI is not itself a scheduler. Reference systemd service/timer units and an installation runbook are provided in backend/deploy/systemd and docs/RETENTION_RUNBOOK.md, but they are not automatically installed or enabled. Production must install them under a controlled service identity with centralized logs, monitoring, and failure alerts. Review the 24-hour threshold against actual upload/assembly durations before enabling automation. A bucket lifecycle rule should independently abort incomplete multipart uploads after one day.

## Completed recording chunk cleanup

A recording may be committed as COMPLETE before its resumable chunks are removed. If that post-commit cleanup fails, the client can retry completion after the row is already COMPLETE, and the request returns idempotently without reassembling or retrying chunk cleanup. The dedicated maintenance command repairs this storage-only residue.

The command is dry-run by default:

```powershell
.\\.venv\\Scripts\\python.exe -m scripts.cleanup_completed_recording_chunks
.\\.venv\\Scripts\\python.exe -m scripts.cleanup_completed_recording_chunks --batch-size 200
```

It scans COMPLETE recording rows in bounded database pages. It removes only chunks for a row that has a non-empty storage key and whose final object is confirmed to exist by the configured StorageBackend. It never removes the final WebM object and never touches chunks belonging to RECORDING, INCOMPLETE, or INTERRUPTED rows. A COMPLETE row with a missing final object is skipped and reported for investigation.

After reviewing the preview, apply explicitly:

```powershell
.\\.venv\\Scripts\\python.exe -m scripts.cleanup_completed_recording_chunks --apply
```

The command verifies that chunk bytes are zero after cleanup. Any storage error or incomplete deletion fails the command rather than silently reporting success. A reference daily systemd timer is provided as `okala-completed-recording-chunk-cleanup.timer`; install and enable it only after confirming the service identity, storage permissions, and dry-run output. It should run on one designated scheduler host because it scans the shared database and uses the configured local or S3 storage adapter.

This maintenance task is separate from candidate retention. It does not delete final recordings, candidate data, question images, or option images.

## Retention and deletion semantics

The approved 90-day candidate retention process deletes recording files and their resumable chunks, plus the designated candidate/attempt data. Question and option images are exam-content assets and are intentionally retained.

For S3, deletion removes all object versions and delete markers for recording objects and their chunk objects. This requires `s3:ListBucketVersions` and `s3:DeleteObjectVersion`. If the provider does not implement version listing/deletion correctly, do not use it for production retention until compatibility is verified.

Image objects are not deleted by candidate retention. Do not configure a bucket-wide expiration rule that deletes exam images or active recordings.

### Example bucket controls

Use the equivalent controls in the selected provider's console/API. These examples are policy templates, not deployable values; replace the bucket and frontend origins.

Block all public access and enable the provider's default server-side encryption. Do not grant anonymous `GetObject`.

Example CORS shape:

```json
{
  "CORSRules": [
    {
      "AllowedOrigins": [
        "https://hr.example.com",
        "https://candidate.example.com"
      ],
      "AllowedMethods": ["GET", "HEAD"],
      "AllowedHeaders": ["Range"],
      "ExposeHeaders": [
        "Accept-Ranges",
        "Content-Range",
        "Content-Length",
        "ETag"
      ],
      "MaxAgeSeconds": 300
    }
  ]
}
```

Example lifecycle rule to abort abandoned multipart uploads:

```json
{
  "Rules": [
    {
      "ID": "abort-incomplete-recording-multipart",
      "Status": "Enabled",
      "Filter": { "Prefix": "recordings/" },
      "AbortIncompleteMultipartUpload": {
        "DaysAfterInitiation": 1
      }
    }
  ]
}
```

Example least-privilege IAM action groups:

- Bucket ARN: `arn:aws:s3:::<BUCKET>`: `s3:ListBucket`, `s3:ListBucketVersions`, `s3:ListBucketMultipartUploads`.
- Object ARN: `arn:aws:s3:::<BUCKET>/*`: `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:DeleteObjectVersion`, `s3:AbortMultipartUpload`, `s3:ListMultipartUploadParts`.

Restrict the IAM policy to the dedicated Okala bucket. If the provider uses a customer-managed encryption key, add the minimum required key permissions separately. For non-AWS providers, map these actions to the provider's equivalent bucket/user policy and verify them with the smoke test.

## Backup and restore

A database backup alone is insufficient. Production backups must cover:

1. PostgreSQL database;
2. recording objects/files;
3. image objects/files.

Use a separate backup account/bucket or provider backup service. If bucket versioning is enabled, note that the application's retention deletion deliberately removes prior versions and delete markers for recording objects; a backup copy must be independent of that deletion scope. Perform a restore test into an isolated environment, then run the read-only storage audit against the restored database and objects.

## Local-to-S3 migration

The migration utility is implemented but has not been run against the user's local files or any real bucket.

From the backend directory, first configure `S3_BUCKET`, `S3_REGION`, endpoint and credentials/IAM settings. Keep `RECORDINGS_DIR` and `IMAGE_UPLOAD_DIR` pointing to the existing local source directories.

Preview first; this performs database/source preflight and destination reads but writes no objects:

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_local_storage_to_s3
.\.venv\Scripts\python.exe -m scripts.migrate_local_storage_to_s3 --json
```

The preflight checks database recording/image references against local files. The manifest includes final WebM files, resumable `.part` chunks, stable sequence `.claim` files, and exam images. It skips stale temporary artifacts, symlinks, and unsupported nested paths. Existing destination objects are fully SHA-256 verified; a differing destination is a hard conflict and is never overwritten.

Only after reviewing the dry-run report and stopping the Backend, candidate uploads, and retention jobs, apply:

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_local_storage_to_s3 --apply --confirm-quiesced
```

Every copied object is read back and verified by size and SHA-256. The utility is resumable: identical destination objects are reported as already present; mismatched objects stop as conflicts. It does not delete source files, modify database rows, or change `STORAGE_BACKEND`.

After a successful migration:
1. Run `python -m scripts.storage_audit` while `STORAGE_BACKEND=s3` is selected.
2. Confirm zero missing recordings/images and investigate every orphan.
3. Switch `STORAGE_BACKEND=s3` in the deployment environment.
4. Start one Backend instance and smoke-test candidate chunk upload, recording completion, HR playback, image display, retention dry-run, and S3 multipart cleanup.
5. Only then scale out to multiple instances.

Do not delete or archive the local source until the S3 audit, real browser smoke tests, backup, and restore test all pass. This migration utility intentionally has no source-deletion option.

## Multi-instance deployment

- Local per-container filesystems are not shared storage. Multiple API instances must use the same managed shared filesystem.
- The S3 adapter supports multiple API instances against one private bucket and uses object-level conditional writes for chunk identity.
- S3 credentials, endpoint reachability, IAM policy, bucket lifecycle, encryption, backup, monitoring and restore must be validated in the target environment.
- The adapter does not perform an automatic migration of existing local files. Migration is a separate, checksum-verified operation and must not run while uploads/retention are mutating the source.

## Automated S3 integration coverage

Backend CI starts a pinned PGSTY Silo server (a community-maintained MinIO-derived S3 implementation) and runs the adapter smoke test against its real S3 API. The test covers conditional chunk writes, assembly, signed GET redirects, ranged playback, image delivery, checksum-verified migration writes, and version-aware deletion.

This is stronger than a fake-client-only test, but it does not certify every S3 provider. It does not replace a smoke test against the selected AWS S3, Cloudflare R2, or other production endpoint, nor does it validate that provider's IAM, browser CORS, network reachability, lifecycle, backup, or restore configuration. Silo project and image details: https://github.com/pgsty/silo and https://hub.docker.com/r/pgsty/silo.

## Operational limitations

- Reference systemd timers for daily retention, stale-temp cleanup, and read-only storage audit are included, but they are not installed or enabled in the target environment by this change.
- No bucket, provider account, IAM role, backup or restore workflow is configured by this change.
- No disk/object capacity alerting is configured by this change.
- The storage audit is a point-in-time consistency check; it does not prove backup recoverability or prevent concurrent writes during the audit.
