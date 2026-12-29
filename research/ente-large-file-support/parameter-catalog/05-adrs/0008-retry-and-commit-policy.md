# 0008. Retry, resume and commit idempotency rules

Status: proposed. Date: 2026-12-11.

## Context and problem statement

Part PUT retries only on HTTP 520 (`multipart.dart:367-373`); any DioException during commit discards the upload (`multipart.dart:17-27`); the lock sweep runs at 4 h (`file_uploader.dart:127-130`) [V].

## Decision drivers

- No re-upload of a finished 50 GB object (FM-012)
- No duplicate uploads (FM-006)
- Match upstream behavior to ease merging

## Considered options

- A. Add retry with backoff on resets and 5xx; before discarding at commit, HeadObject the key: Small change; large saving.
- B. Leave as is: No fork delta; accepts hours of rework.
- C. Heartbeat the lock instead of a fixed 4 h sweep: Fixes FM-006; touches SQLite schema.

## Decision outcome

Proposed: A and C as separate patches after T-031 to T-033 show the failures. Linked: P-043, P-046, RK-23, RK-24.
