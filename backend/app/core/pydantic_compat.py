from typing import Literal, get_origin

from pydantic.json_schema import GenerateJsonSchema


def patch_json_schema_nested_literals() -> None:
    try:
        GenerateJsonSchema()
        return
    except AttributeError:
        pass

    import os
    import pydantic.json_schema as json_schema

    def build_schema_type_to_method(self: GenerateJsonSchema) -> dict:
        mapping = {}
        core_schema_types = []
        for item in json_schema.get_literal_values(json_schema.CoreSchemaOrFieldType):
            if get_origin(item) is Literal:
                core_schema_types.extend(json_schema.get_literal_values(item))
            else:
                core_schema_types.append(item)
        for key in core_schema_types:
            method_name = f'{key.replace("-", "_")}_schema'
            try:
                mapping[key] = getattr(self, method_name)
            except AttributeError as exc:
                if os.getenv("PYDANTIC_PRIVATE_ALLOW_UNHANDLED_SCHEMA_TYPES"):
                    continue
                raise TypeError(
                    f"No method for generating JsonSchema for core_schema.type={key!r} "
                    f"(expected: {type(self).__name__}.{method_name})"
                ) from exc
        return mapping

    GenerateJsonSchema.build_schema_type_to_method = build_schema_type_to_method


def apply_pydantic_json_schema_compat() -> None:
    patch_json_schema_nested_literals()
