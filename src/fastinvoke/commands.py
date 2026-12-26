"""Compile a trusted Python callable into a reusable command description.

compile_command inspects the signature and resolves type hints with Annotated metadata.
It separates payload fields from context, background tasks, named dependencies and
uploads. Unsupported parameter kinds, conflicting markers and ambiguous aliases are
rejected before the handler runs.

CompiledCommand stores the callable, validation model and binding metadata. Its validate
method checks payload fields and offloads file binding when needed; host injections are
supplied later. describe returns a deep copy so consumers can inspect or edit schema
information without mutating the stored description. A return annotation describes the
handler rather than validating its output.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import asdict
from typing import Annotated, Any, Literal, TypeVar, get_args, get_origin, get_type_hints

from annotated_doc import Doc

from ._compat import CompatBaseModel, _input_names, _payload_model, _payload_schema
from ._dataclass import dataclass
from .background import BackgroundTasks
from .concurrency import run_in_threadpool
from .datastructures import File, FileParameter, UploadFile, _bind_files
from .dependencies import Depends
from .exceptions import InvalidRegistrationError
from .validation import _validate, to_wire


class _SignatureError(InvalidRegistrationError, TypeError):
    """Keep invalid signatures catchable as TypeError."""


@dataclass(frozen=True, slots=True)
class CompiledCommand:
    """Reusable argument binder and inspection data for one registered function."""

    func: Annotated[Callable[..., Any], Doc("Original handler.")]
    validator: Annotated[
        type[CompatBaseModel] | None, Doc("Native model for payload arguments only.")
    ]
    dependencies: Annotated[dict[str, tuple[type, str | None]], Doc("Explicit dependency keys.")]
    context: Annotated[str | None, Doc("Application context parameter, if declared.")]
    background: Annotated[str | None, Doc("Background task parameter, if declared.")]
    file_parameters: Annotated[dict[str, FileParameter], Doc("Transport file policies.")]
    _aliases: dict[str, str]
    _description: dict[str, Any]

    def describe(
        self,
    ) -> Annotated[dict[str, Any], Doc("Detached JSON metadata for trusted introspection.")]:
        """Return the cached signature description without resolving dependencies."""
        return deepcopy(self._description)

    async def validate(
        self,
        args: Annotated[dict[str, Any] | None, Doc("Named JSON arguments.")],
        files: Annotated[Mapping[str, UploadFile] | None, Doc("Open transport uploads.")] = None,
    ) -> Annotated[dict[str, Any], Doc("Validated arguments excluding host injections.")]:
        """Bind external arguments; run in a worker for blocking file streams."""
        bound = _validate(self.validator, self._aliases, self._description["params"], args)
        if self.file_parameters or files is not None:
            bound.update(await run_in_threadpool(_bind_files, self.file_parameters, files))
        return bound


def _check_type(hint: Any) -> None:
    """Reject non-data annotations that native validators can accept too broadly."""
    origin = get_origin(hint)
    if hint is type or hint is object or origin in (type, Callable) or isinstance(hint, TypeVar):
        raise _SignatureError(f"Unsupported command argument type: {hint}")
    if origin is Annotated:
        hint, *metadata = get_args(hint)
        if any(isinstance(item, (Depends, File)) for item in metadata):
            raise _SignatureError("Depends and File must mark the entire parameter")
        _check_type(hint)
    elif origin is not Literal:
        for arg in get_args(hint):
            _check_type(arg)


def _aliases(name: str) -> set[str]:
    """Accept Python and JavaScript spellings for a command parameter."""
    head, *tail = name.split("_")
    return {name, head + "".join(piece.capitalize() for piece in tail)}


def _type_label(hint: Any) -> str:
    """Describe a type without embedding Annotated metadata."""
    if get_origin(hint) is Annotated:
        hint = get_args(hint)[0]
    return str(hint) if get_origin(hint) else getattr(hint, "__name__", str(hint))


def compile_command(
    func: Annotated[Callable[..., Any], Doc("Trusted handler to inspect.")],
    context_type: Annotated[type | None, Doc("Exact application context type.")] = None,
) -> Annotated[CompiledCommand, Doc("A reusable validation and injection plan.")]:
    """Compile the signature once; reject ambiguous inputs before registration."""
    try:
        signature = inspect.signature(func)
        hints = get_type_hints(func, include_extras=True)
    except Exception as error:
        raise _SignatureError(f"Cannot resolve command annotations: {error}") from error
    fields: dict[str, Any] = {}
    files: dict[str, FileParameter] = {}
    dependencies: dict[str, tuple[type, str | None]] = {}
    context = background = None
    sources = {}
    docs = {}
    for name, param in signature.parameters.items():
        if param.kind not in (param.KEYWORD_ONLY, param.POSITIONAL_OR_KEYWORD):
            raise _SignatureError("Commands only accept named arguments")
        hint = base = hints.get(name, Any)
        metadata: list[Any] = []
        if get_origin(hint) is Annotated:
            base, *metadata = get_args(hint)
        markers = [item for item in metadata if isinstance(item, (Depends, File))]
        if len(markers) > 1:
            raise _SignatureError(f"Conflicting Depends or File markers for '{name}'")
        marker = markers[0] if markers else None
        required = param.default is inspect.Parameter.empty
        special = base is BackgroundTasks or (context_type is not None and base is context_type)
        if marker or special or base is UploadFile:
            if not required:
                raise _SignatureError(f"Injected or file parameter '{name}' cannot have a default")
            if special and marker:
                raise _SignatureError(f"Ambiguous injection for '{name}'")
        if isinstance(marker, File) or base is UploadFile:
            if isinstance(marker, Depends) or base not in (bytes, UploadFile):
                raise _SignatureError("File requires bytes or UploadFile without Depends")
            files[name] = FileParameter(base is bytes, (marker or File()).max_bytes)
            sources[name] = "file"
        elif isinstance(marker, Depends):
            if not isinstance(base, type) or base is Any or get_origin(base) is not None:
                raise _SignatureError("Depends requires a concrete class")
            dependencies[name] = (base, marker.name)
            sources[name] = "dependency"
        elif base is BackgroundTasks:
            if background is not None:
                raise _SignatureError("Only one BackgroundTasks parameter is supported")
            background = name
            sources[name] = "background"
        elif special:
            if context is not None:
                raise _SignatureError("Only one context parameter is supported")
            context = name
            sources[name] = "context"
        else:
            if name.startswith("_"):
                raise _SignatureError(f"Private argument '{name}' is not a payload field")
            _check_type(base)
            sources[name] = "payload"
            fields[name] = (hint, ... if required else param.default)
            docs[name] = next((m.documentation for m in metadata if isinstance(m, Doc)), None)
    info: dict[str, Any] = {
        "handler": f"{func.__module__}.{func.__qualname__}",
        "async": inspect.iscoroutinefunction(func),
        "params": list(fields),
        "injected": [key for key in sources if key not in fields and key not in files],
        "sources": sources,
        "return_type": _type_label(hints.get("return", Any)),
        "fields": {},
        "schema": {"type": "object", "properties": {}, "additionalProperties": False},
    }
    if files:
        info["files"] = {key: asdict(policy) for key, policy in files.items()}
    aliases: dict[str, str] = {}
    reserved = {alias for key in sources if key not in fields for alias in _aliases(key)}
    model = None
    if fields:
        try:
            model = _payload_model(fields)
            schema = info["schema"] = to_wire(_payload_schema(model))
            for name, (hint, default) in fields.items():
                native = _input_names(model, name)
                spellings = _aliases(name).union(native)
                if spellings.intersection(reserved) or spellings.intersection(aliases):
                    raise _SignatureError(f"Ambiguous alias for '{name}'")
                aliases.update(dict.fromkeys(spellings, native[0]))
                prop = schema["properties"][name]
                if docs[name]:
                    prop.setdefault("description", docs[name])
                info["fields"][name] = {
                    "type": _type_label(hint),
                    "aliases": sorted(spellings),
                    "required": name in schema.get("required", []),
                }
                if default is None:
                    prop.setdefault("default", None)
        except _SignatureError:
            raise
        except Exception as error:
            raise _SignatureError(
                f"Invalid command payload fields {list(fields)}: {error}"
            ) from error
    return CompiledCommand(func, model, dependencies, context, background, files, aliases, info)
