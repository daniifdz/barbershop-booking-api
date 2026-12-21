"""Every text a client sends in a body must use NulFreeStr (see app/texts.py).

The routes are read from the app itself, so a new endpoint is checked without
adding it here.
"""

from typing import Annotated, Any, get_args, get_origin

from fastapi.routing import APIRoute
from pydantic import AfterValidator, BaseModel, EmailStr

from app.main import app
from app.texts import reject_nul

# (schema, field) pairs that may stay without the check, each with its reason.
EXCEPTIONS = {
    # Login must answer 401, never 422, so accounts made before the rule can log in.
    ("LoginRequest", "password"),
    # Its format regex allows only digits and separators, and has its own message.
    ("UserCreate", "phone"),
    # Same as the login password: a password with NUL must still match (403, not 422).
    ("DeleteAccountRequest", "password"),
    # Same: the current password is only compared with the hash (403, not 422).
    ("ChangePasswordRequest", "current_password"),
}


def api_routes(routes) -> list[APIRoute]:
    """All APIRoutes, including those inside included routers and mounts."""
    found = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        # FastAPI 0.165 wraps included routers; Starlette mounts have `routes`.
        router = getattr(route, "original_router", None)
        children = router.routes if router is not None else getattr(route, "routes", None)
        if children:
            found.extend(api_routes(children))
    return found


def params(dependant, kind: str) -> list:
    """The `kind` parameters of a route, including those of its dependencies."""
    found = list(getattr(dependant, kind))
    for sub in dependant.dependencies:
        found += params(sub, kind)
    return found


def checks_nul(metadata) -> bool:
    return any(
        isinstance(item, AfterValidator) and item.func is reject_nul for item in metadata
    )


def unchecked_text(annotation: Any, metadata: list, where: str) -> list[str]:
    """The places under `annotation` that take a str without the NUL check."""
    if get_origin(annotation) is Annotated:
        inner, *extra = get_args(annotation)
        return unchecked_text(inner, [*metadata, *extra], where)
    if annotation is EmailStr:
        return []  # EmailStr already rejects NUL with 422 and does not echo it.
    if annotation is str:
        return [] if checks_nul(metadata) else [where]
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        missing = []
        for name, field in annotation.model_fields.items():
            if (annotation.__name__, name) in EXCEPTIONS:
                continue
            missing += unchecked_text(
                field.annotation, field.metadata, f"{annotation.__name__}.{name}"
            )
        return missing
    # list[...], X | None, dict[...]: check each type inside.
    missing = []
    for arg in get_args(annotation):
        missing += unchecked_text(arg, [], f"{where}[item]")
    return missing


def test_walk_finds_the_known_routes():
    # Guards against passing because the walk found nothing.
    paths = {route.path for route in api_routes(app.routes)}
    assert {"/auth/register", "/auth/login", "/barbers", "/services"} <= paths


def test_every_body_text_field_rejects_nul():
    missing = []
    for route in api_routes(app.routes):
        for param in params(route.dependant, "body_params"):
            for place in unchecked_text(
                param.field_info.annotation, param.field_info.metadata, param.name
            ):
                missing.append(f"{place} ({', '.join(sorted(route.methods))} {route.path})")

    assert not missing, (
        "These body text fields accept NUL, which PostgreSQL rejects with a 500. "
        "Type them as app.texts.NulFreeStr, or add them to EXCEPTIONS with a reason:\n  "
        + "\n  ".join(sorted(set(missing)))
    )


def test_no_text_in_query_or_path_parameters():
    # Not covered by the check above; fail here so it is not forgotten.
    text_params = [
        f"{param.name} ({route.path})"
        for route in api_routes(app.routes)
        for kind in ("query_params", "path_params")
        for param in params(route.dependant, kind)
        if unchecked_text(param.field_info.annotation, param.field_info.metadata, param.name)
    ]
    assert not text_params, f"Text query/path parameters need NulFreeStr: {text_params}"
