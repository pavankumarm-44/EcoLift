# EcoLift final refinement

v1.0.0 release candidate prepared after all eight planned source releases and user feedback. All prior feature IDs retained in the source; refinement and staging acceptance described in V1_ACCEPTANCE.md. Production readiness remains dependent on live testing, provider setup, legal review and backup/recovery drills.

---

# Revised eight-version roadmap

Nine original phases must fit eight versions, including the existing v0.1. The customer and advanced booking phases overlap and are combined in v0.2; the security phase is continuous across all releases and receives its final dedicated hardening alongside sustainability in v0.8. No feature IDs removed. All future releases require verification of the latest GitHub commit before development, a full ZIP, migration notes and tests. The user pushes and deploys the ZIP.

| Version | Scope | Feature IDs |
|---|---|---|
| v0.1 | Existing baseline/customer foundation | C01–C03, B01, B04 |
| v0.2 | Complete Phase 1 + Phase 2, PWA + branding | C01–C12, B01–B10 |
| v0.3 | Phase 3 — admin operations and fleet | A01–A14 |
| v0.4 | Phase 4 — worker experience | W01–W12 |
| v0.5 | Phase 5 — payments and finance | P01–P09 |
| v0.6 | Phase 6 — notifications and communication | N01–N08 |
| v0.7 | Phase 7 — logistics and automation | L01–L09 |
| v0.8 | Phase 8 sustainability + final Phase 9 security and quality | S01–S08, SEC-01–SEC-16 |

Security (password hashing, ownership, CSRF, safe uploads, migrations, concurrency, privacy) is required from each release, not postponed. v0.8 targets all remaining security and sustainability features; completion is contingent on actual acceptance tests and required external services. Total original register: 98 IDs; C/B features overlap with v0.1 baseline and are counted once.

v0.8 source release prepared. All eight releases are now represented in source, but production acceptance, external provider configuration, manual privacy operations and deployment verification remain open. See SECURITY_SETUP.md.
