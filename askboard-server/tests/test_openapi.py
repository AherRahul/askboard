"""The OpenAPI document the web app's types are generated from (`npm run api:types`)."""

from app.main import app


def test_schema_names_are_unique() -> None:
    # Two request or response models with the same class name (say `ColumnOut` in two modules) make FastAPI rename
    # BOTH components to module paths such as `app__connections__schemas__ColumnOut`, so the web's
    # `Schemas['ColumnOut']` disappears on the next type generation. Give the newer class a name of its own.
    # (Generic models such as `Envelope_list_ColumnOut__` have double underscores too, but never a module path.)
    doubled = sorted(name for name in app.openapi()["components"]["schemas"] if name.startswith("app__"))
    assert doubled == [], f"rename the models behind {doubled}"
