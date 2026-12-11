# 0002. Where the file-size cap lives: client constants or a server-advertised value

Status: proposed. Date: 2026-12-11.

## Context and problem statement

Three gates disagree today: web compares plaintext with `>=` (`upload-service.ts:529`), mobile compares estimated encrypted bytes with `>` (`file_uploader.dart:955-959`), the server compares encrypted bytes with `<=` (`file.go:88`) [V]. Clients hold their own constants.

## Decision drivers

- One source of truth (FM-002)
- Backward compatibility with stock clients
- Smallest client change
- Ability to lower the cap per account

## Considered options

- A. Keep three constants, change all three (patch 0001): Works now; stays fragile; three places to maintain.
- B. Server config `max_file_size`; clients fetch it from the existing feature-flag response: One place; needs client change and an API field; old clients keep their constant.
- C. Remove client gates; trust server rejection: Late failure after hash and encrypt (hours); poor UX.

## Decision outcome

Proposed: A for the first build, B for the upstream proposal. Consequence: T-004 checks agreement. Linked: P-002, P-005, P-006, P-145 (feature_flag_design).
