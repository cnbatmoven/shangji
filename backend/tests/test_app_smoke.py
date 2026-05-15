from pydantic.json_schema import GenerateJsonSchema

from app.main import app


def test_pydantic_json_schema_generator_can_initialize() -> None:
    GenerateJsonSchema()


def test_app_openapi_schema_can_be_generated() -> None:
    schema = app.openapi()

    assert schema["openapi"].startswith("3.")
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/search/tenders" in schema["paths"]
