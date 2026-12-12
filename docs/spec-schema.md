# Mapping spec (spec_version 0.1)

Source of truth: `backend/app/models/spec.py` (Pydantic) and
`frontend/src/app/models/spec.ts`. Keep both in step.
Example: `samples/crm_customer/spec.json`.

`rule_type`: direct, trim, type_conversion, masking, lookup, constant, audit,
generated, derived, business_rule_required.

`status`: recommended, review, gap → after review: approved / rejected.
