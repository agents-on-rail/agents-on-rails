"""Chapter 16 exercise: tools from the courier's API, read-only, behind the allow list."""

from pathlib import Path

from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import OpenAPIToolset

SPEC = (Path(__file__).parent / "courier.openapi.json").read_text()

# One tool per operation. The API can also redirect parcels, which a support bot must not do,
# so only the read-only tool is put on the allow list.
courier = OpenAPIToolset(spec_str=SPEC, spec_str_type="json")
READ_ONLY = {"get_parcel_status"}
