import importlib

from .base import Backend


class BackendError(RuntimeError):
    pass


def create(name: str, module: str | None = None, host: str = "127.0.0.1", port: int = 55957) -> Backend:
    """Creates the backend selected by TELETASK_BACKEND (doip|custom) and TELETASK_BACKEND_MODULE."""
    if name == "doip":
        from .doip import DoipBackend

        return DoipBackend(host, port)
    if name == "custom":
        if not module:
            raise BackendError("TELETASK_BACKEND=custom needs TELETASK_BACKEND_MODULE=package.module:ClassName")
        return load_class(module)()
    raise BackendError(f"Unknown TELETASK_BACKEND '{name}', expected doip or custom")


def load_class(path: str) -> type[Backend]:
    module_name, _, class_name = path.partition(":")
    if not module_name or not class_name:
        raise BackendError(f"Invalid TELETASK_BACKEND_MODULE '{path}', expected package.module:ClassName")
    try:
        cls = getattr(importlib.import_module(module_name), class_name)
    except (ImportError, AttributeError) as error:
        raise BackendError(f"Cannot load backend '{path}': {error}") from error
    if not (isinstance(cls, type) and issubclass(cls, Backend)):
        raise BackendError(f"'{path}' is not a subclass of app.backends.base.Backend")
    return cls
