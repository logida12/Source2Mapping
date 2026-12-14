# Mapping spec (spec_version 0.1)

Source of truth: `backend/app/models/spec.py` (Pydantic) and
`frontend/src/app/models/spec.ts`. Keep both in step.
Example: `samples/crm_customer/spec.json`.

`rule_type`: direct, trim, type_conversion, masking, lookup, constant, audit,
generated, derived, business_rule_required.

With several source tables, `source_tables` lists them (main table first, alias `src`) and `joins` says how
each other table is joined: `keys`, `kind` (left or inner), `latest_by` (use the newest row per key) and `where`.
Columns of joined tables are named `alias.COLUMN` in `source_profile`, `source_columns` and SQL; columns of the
main table keep their plain name. With one source table, `joins` is empty.

`status`: recommended, review, gap → after review: approved / rejected.
