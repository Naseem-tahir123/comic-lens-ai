# Plan NNN: <Feature Name>

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
<!-- The design in a few paragraphs, plus a diagram if useful. -->

## 2. File layout
<!-- New and modified files, with a one-line purpose for each. -->
```
path/to/file.py      # purpose
```

## 3. Data models / schemas
<!-- Entities, Pydantic schemas, TypeScript types (generated), and enums. -->

## 4. Contracts
<!-- Function signatures (pipeline), HTTP endpoints (API), or component props (UI). -->

## 5. Reuse from existing code
| Existing | New location | Changes |
|---|---|---|

## 6. Dependencies
<!-- Every new dependency, with a justification (Constitution X). -->
| Package | Version | Why |
|---|---|---|

## 7. Constitution gates
- [ ] I: Spec Approved; every FR maps to a task
- [ ] II: Bubble identity respected (no re-OCR matching on the main path)
- [ ] III: Pipeline stays framework-agnostic; models are singletons
- [ ] IV: Config via Settings; no secrets in code or logs
- [ ] V: Typed contracts; error envelope; generated TS types
- [ ] VI: Tests cover every AC; Gemini mocked
- [ ] VII: Runs in a single CPU container on port 7860 with ephemeral or `/data` storage
- [ ] VIII: Upload and archive safety
- [ ] IX: Parity preserved
- [ ] X: No unjustified dependencies or abstractions

## 8. Complexity / deviations
<!-- Justify any failed gate. -->

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|

## 10. Verification
<!-- The exact commands and manual steps that prove the spec's ACs. -->
