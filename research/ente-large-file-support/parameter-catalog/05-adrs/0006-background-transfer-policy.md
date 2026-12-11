# 0006. Foreground-only uploads versus background and push

Status: proposed. Date: 2026-12-11.

## Context and problem statement

A self-hosted build receives no silent push (`push.go` needs Google FCM credentials [V]). iOS gives short background windows. A 50 GB upload at 20 Mbps needs 5.56 h [I].

## Decision drivers

- Unattended transfer (R14)
- iOS platform limits
- Engineering cost
- User behavior (swipe away)

## Considered options

- A. Accept foreground-only for large files; add keep-awake, progress and stall alerts: Cheap; needs user discipline.
- B. Run a household push relay (APNs with own key): Restores wake-ups; needs the paid program and a relay service.
- C. Ingest large videos through the Mac desktop client: No iOS limits; manual step; PhotoKit not available on desktop (H-25).

## Decision outcome

Proposed: A for the first build, with C as the documented path for the first 12 TB import; B is a later option. Linked: P-035, P-036, RK-01, T-043.
