# Chapter 16 exercise

A sample solution: tools from the courier's API, read-only, behind the allow list.

- `courier.openapi.json` is the courier's OpenAPI specification, with two operations: `getParcelStatus` and `redirectParcel`.
- `courier.py` makes an `OpenAPIToolset` from it. ADK creates one tool for each operation, named after its `operationId` in snake case, so `getParcelStatus` becomes `get_parcel_status`. `READ_ONLY` names the only one a support bot should have: `get_parcel_status`. Redirecting a parcel changes something in the real world, so it never goes on the allow list.
- `test_courier.py` checks both halves: the toolset does create both tools, and with `READ_ONLY` added to the technical agent's allow list, the policy plugin lets only that one through.

The tests call no model and no network: the toolset only reads the specification. Run them from the chapter folder (`~/agents-on-rails/chapters/ch16`):

```bash
python -m pytest -q exercises/ch16
```
