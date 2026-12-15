# Technical Support Access Boundary

## Roles

- `OPS_ADMIN`: manages organizations, HR accounts, and technical-support accounts.
- `TECH_SUPPORT`: reads service health, a limited operational-error feed and content-blind operational activity counts only.
- `HR`: continues to use the existing HR authentication cookie and organization-scoped product APIs.

The operations login endpoint authenticates both operations roles, but every management endpoint checks `OPS_ADMIN` and every diagnostics endpoint checks `TECH_SUPPORT` on the server. Hiding a page or navigation item is not treated as an authorization control.

## Technical-support visibility

The support dashboard may display only:
- application availability at the time of the request;
- database connectivity using a minimal `SELECT 1` check;
- storage backend type and non-secret configuration/access status;
- error identifier, timestamp, HTTP method, route template, and exception class;
- AI engine (`rules`/`provider`), whether a provider is configured, and the model name when the provider engine is selected (Spec 10);
- operational activity for a 1–168 hour window (default 24): attempt status counts, incomplete/interrupted recording counts, counts of the seven operational event types (camera/screen interruption, recording resumed, network offline/online, re-entry, concurrent-session block) and the latest 50 such events with time, type and the first 8 characters of the attempt id (Spec 10, NFR-08).

It must not expose question text, answer content, answer keys, candidate contact details, recordings, recording URLs, Excel exports, raw request paths, request bodies, SQL parameters, stack traces, secrets, or storage filesystem paths.

Operational activity is computed from the database on each request, across all organizations, and never includes organization or exam titles, candidate identity or contact details, scores, HR decisions, link tokens, recording paths or event metadata. Attempt statuses are the raw stored values: an attempt past its deadline that the expiry job has not finalized yet is still counted as IN_PROGRESS.

Operational errors are captured in a bounded in-process buffer (up to 200 events). They are newest-first and disappear on process restart; in multi-worker deployments each worker has its own buffer. This is a lightweight MVP support view, not a substitute for centralized log aggregation, retention, alerting, or cross-instance observability.

For S3-compatible storage, the current health view reports whether basic configuration is present. It deliberately does not claim that the remote endpoint or bucket is reachable because no live object-storage health probe is performed here.

## Provisioning

An operations administrator creates and disables technical-support accounts from the operations panel. Passwords are hashed before persistence and are never returned by the API. Technical-support users sign in through the operations login page and are routed to the restricted support dashboard.

## Migration

Apply `007_system_admin_roles.sql` after the candidate-profile migration. Existing system-admin accounts receive the `OPS_ADMIN` role by default.
