# 0003. Part size and the file-size ceiling

Status: proposed. Date: 2026-12-11.

## Context and problem statement

Ceiling = part size x 10,000 parts. At 20 MiB the ceiling is 195.3125 GiB; patch 0001 caps encrypted bytes at 194 GiB, leaving 67 spare parts (10,000 - 9,933) [I]. Backends and the client part loop may differ in part limits [A].

## Decision drivers

- Owner need: more than 50 GB (R10), no stated need above 194 GiB
- Per-part retry cost (20 MiB at 5 Mbps = 33.6 s)
- SQLite and URL-list size (P-047)
- Client and backend compatibility

## Considered options

- A. Keep 20 MiB parts; ceiling 194 GiB: No protocol change; satisfies the stated need.
- B. Adaptive part size (for example 64 MiB above 100 GiB); ceiling 625 GiB: Removes the practical cap; client change; bigger retry unit.
- C. Part count above 10,000: Impossible on S3-class stores [A].

## Decision outcome

Proposed: A. B is the path to R10's wording 'no application-imposed ceiling' and is listed in `11-open-questions.md` Q-01. Linked: P-010, P-011, RK-25.
