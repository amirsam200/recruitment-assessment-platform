# Self-hosted Silo deployment

This directory contains an optional reference deployment for a self-hosted S3-compatible object store. It is an example implementation for evaluation and testing, not a storage-provider selection or deployment decision for Okala. The pinned image tag matches the Silo release exercised by the repository's live S3 integration test. The deployment exposes only the S3 API on loopback; a TLS reverse proxy provides the browser-reachable HTTPS endpoint required by presigned recording and image URLs.

This is a deployment template, not an instruction to expose the storage server directly to the public Internet. Review the selected release and host hardening before production use.

## Architecture

```text
Candidate / HR browser
        |
        | HTTPS GET/HEAD + short-lived signed URL
        v
objects.example.com (Caddy / TLS)
        |
        v
127.0.0.1:9000 (Silo S3 API)
        |
        v
/srv/okala/silo/data (persistent dedicated disk)

Okala Backend ---- HTTPS S3 API ----^
        |
        +-- PostgreSQL (separate service and backup)
```

The same public HTTPS endpoint is used in the Backend's `S3_ENDPOINT_URL` because the Backend generates presigned URLs that are followed by the browser. Ensure the server itself can resolve and reach that hostname (public DNS with hairpin routing, or split DNS resolving to the reverse proxy's private address). Do not use an endpoint hostname that is only resolvable inside the Docker network.

## Host preparation

Use a dedicated Linux host or VM with:
- Docker Engine and Docker Compose plugin.
- A persistent disk mounted at `/srv/okala` (prefer a separate data volume, not the OS root disk).
- A public DNS name such as `objects.example.com` pointing to the host.
- A TLS reverse proxy. The supplied Caddyfile is an example; an existing hardened proxy may be used instead.
- Firewall rules allowing HTTPS from the intended browser networks, while keeping TCP 9000 inaccessible externally. Restrict SSH and administrative access separately.

Create the data directory and restrict it to the Silo service's effective UID/GID. Determine that identity from the pinned image and verify it after startup; do not blindly chown to an assumed UID.

## Start Silo

From this directory on the storage host:

```bash
sudo install -d -m 0750 /srv/okala/silo/data
cp .env.example .env
chmod 0600 .env
```

Edit `.env` and replace both root credentials with unique high-entropy values. Keep this file outside source control and make it readable only by the deployment administrator. Do not reuse the Backend's S3 application credentials as the Silo root credentials.

Start the pinned release:

```bash
docker compose up -d
docker compose ps
curl --fail --silent http://127.0.0.1:9000/minio/health/ready
```

The S3 API is bound to loopback only. The Silo console is not published by this Compose file. If administrative console access is required, use a temporary SSH tunnel or another authenticated private management path; do not expose the console publicly.

Inspect startup logs and verify that the data directory is mounted on the intended persistent disk:

```bash
docker compose logs --tail=200 silo
docker inspect "$(docker compose ps -q silo)" --format '{{json .Mounts}}'
```

## TLS reverse proxy

Copy `Caddyfile.example` into the existing Caddy configuration, replace the example hostname, and reload Caddy. The reverse proxy must preserve the incoming `Host` header and the full request path/query string. S3 Signature V4 presigned URLs are host-sensitive; rewriting the host or path can invalidate signatures.

The proxy must allow `GET` and `HEAD` requests with the `Range` header and must pass through `Accept-Ranges`, `Content-Range`, `Content-Length`, and `ETag` response headers. Video seeking depends on correct HTTP Range behavior. Test a real signed URL from a browser outside the storage host.

Do not place a cache in front of the private object endpoint. Do not rewrite bucket paths, query parameters, or signed headers. Use HTTPS end-to-end where possible; the supplied Caddy example terminates TLS and proxies to the loopback Silo API.

## Create the private bucket and least-privilege application identity

Install a trusted S3-compatible `mc` client on the administrator workstation or storage host. The following example uses local shell variables so secrets do not need to be written into command history. Run it from this directory after editing `okala-app-policy.json` and `cors.json` for the actual bucket name and frontend origins.

```bash
read -r -p "Silo root access key: " SILO_ROOT_USER
read -r -s -p "Silo root secret key: " SILO_ROOT_PASSWORD; echo
read -r -p "Okala application access key: " OKALA_S3_ACCESS_KEY
read -r -s -p "Okala application secret key: " OKALA_S3_SECRET_KEY; echo

mc alias set okala-silo http://127.0.0.1:9000 "$SILO_ROOT_USER" "$SILO_ROOT_PASSWORD"
mc mb --ignore-existing okala-silo/okala-private
mc anonymous set none okala-silo/okala-private
mc admin policy create okala-silo okala-app-policy okala-app-policy.json
mc admin user add okala-silo "$OKALA_S3_ACCESS_KEY" "$OKALA_S3_SECRET_KEY"
mc admin policy attach okala-silo okala-app-policy --user "$OKALA_S3_ACCESS_KEY"
mc cors set okala-silo/okala-private cors.json
```

The policy grants only the bucket listing, object read/write/delete, version cleanup, and multipart operations used by the current adapter and retention code. If you change the bucket name, update the resource ARNs in the policy file. If you change frontend hostnames, update the exact origins in the CORS file. Do not use wildcard origins with credentialed/private object delivery.

Copy the generated application credentials into the Backend's secret manager or protected environment file. Do not put Silo root credentials in the Backend configuration. The application environment should include:

```dotenv
APP_ENV=production
STORAGE_BACKEND=s3
S3_ENDPOINT_URL=https://objects.example.com
S3_REGION=us-east-1
S3_BUCKET=okala-private
S3_ADDRESSING_STYLE=path
S3_ACCESS_KEY_ID=<application-access-key>
S3_SECRET_ACCESS_KEY=<application-secret-key>
S3_RECORDING_URL_TTL_SECONDS=3600
S3_IMAGE_URL_TTL_SECONDS=300
S3_ASSEMBLY_TEMP_DIR=/srv/okala/tmp/recording-assembly
```

The Backend host must be able to reach `https://objects.example.com`. Each Backend instance needs its own protected, writable assembly temp directory with sufficient free disk space. Run the existing stale-temp cleanup timer on every Backend instance.

## Initial verification before switching the application

1. Confirm the Silo readiness endpoint is healthy locally and through the HTTPS reverse proxy.
2. Confirm the bucket is private and the application identity cannot create buckets or administer Silo users/policies.
3. From the Backend host, run the storage bucket access preflight using the configured application identity.
4. Upload, read back, and delete a disposable test object using the application identity.
5. Generate a short-lived presigned GET URL and open it from a browser on a separate network. Verify HTTP 200 and a Range request returning HTTP 206 with correct Content-Range.
6. Verify browser CORS from the exact HR and Candidate origins.
7. Run the storage audit and confirm no missing referenced objects.
8. Verify disk monitoring, log collection, backup and isolated restore before using real candidate recordings.

Do not set `STORAGE_BACKEND=s3` on the live Backend until all checks pass. Keep the existing local storage intact during initial S3 validation.

## Backup and recovery

The Silo data directory is the primary object store, not a backup. A second disk in the same server is not an adequate disaster-recovery copy. Back up the bucket to a separate host, NAS in a separate failure domain, or independent off-site destination using a documented, checksum-verified procedure. Protect backup credentials separately from Silo root and Okala application credentials.

Do not enable lifecycle deletion, Object Lock, or versioning policies until their interaction with the application's 90-day retention behavior is reviewed. Bucket versioning alone is not a backup; the application retention process is allowed to delete old object versions to satisfy the approved deletion policy. Follow [BACKUP_RESTORE_RUNBOOK.md](../../docs/BACKUP_RESTORE_RUNBOOK.md) for the restore drill and evidence requirements.

## Upgrade policy

- Keep the Silo image tag pinned. Do not use `latest`.
- Read release notes and backup the data volume before every upgrade.
- Test upgrades and S3 API compatibility in a separate bucket/host first.
- Keep a rollback plan for the image version and a recoverable data backup.
- Never run two different Silo versions concurrently against the same writable data directory.
