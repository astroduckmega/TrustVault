# TrustVault: Build Plan

A secure document-sharing system where the wrong person cannot reach a file, access is provable, and revocation takes effect immediately.

This is a plan. Nothing here has been built or tested yet.

## How I work as a forward deployed engineer

1. Clarify what the client means before writing code.
2. Build the risky part (enforcement and audit) first.
3. Attack my own system before anyone else does.
4. Demo working slices early.
5. State the limits plainly.

## Documents

| File | Contents |
|---|---|
| [01-discovery.md](01-discovery.md) | Scope, assumptions, open questions, limits |
| [02-architecture.md](02-architecture.md) | Stack, components, project layout |
| [03-data-model.md](03-data-model.md) | Tables, constraints, database roles |
| [04-api.md](04-api.md) | Endpoints, responses, pages |
| [05-access-control.md](05-access-control.md) | Authentication and guarantees G1 to G4 |
| [06-audit-trail.md](06-audit-trail.md) | Guarantee G5 |
| [07-testing.md](07-testing.md) | Permission matrix and attack tests |
| [08-delivery.md](08-delivery.md) | Build phases, deployment, demo, handover |
| [09-admin-safeguards.md](09-admin-safeguards.md) | Limits on admin powers, so misuse is visible and reversible |

## The hard gate

| ID | Guarantee | Covered in |
|---|---|---|
| G1 | No unauthorised access | 05, 07 |
| G2 | Revoke is immediate | 05, 07 |
| G3 | Permission levels are enforced | 04, 05 |
| G4 | Only owners or admins manage a document | 05 |
| G5 | Audit trail is complete and tamper-evident | 03, 06 |
