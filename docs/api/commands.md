# Command signatures

`compile_command(handler, context_type=None)` inspects trusted Python code once. Registration does not run providers or handlers. Use named parameters, not positional-only arguments, `*args` or `**kwargs`. Forward references must resolve in the handler's defining namespace.

```python
from typing import Annotated
from annotated_doc import Doc
from pydantic import Field
from fastinvoke.commands import compile_command


def search(page_size: Annotated[int, Field(gt=0), Doc("Rows per page.")] = 10) -> int:
    return page_size


command = compile_command(search)
assert command.describe()["params"] == ["page_size"]
# In an async caller:
# kwargs = await command.validate({"pageSize": 20}, files=None)
# assert search(**kwargs) == 20
```

`await command.validate(args, files)` returns Python keyword arguments, including native nested model instances. It never binds host injections. An absent or null `args` means no arguments. A nullable annotation alone is still required. Untyped fields and `Any` accept JSON values only. Use either the Python name, camelCase or a flat native input alias, never two spellings for one argument. Extra fields and injection attempts fail with `CommandException`. Validation details contain only safe field locations and categories, not validator messages or input.

## Sources and files

- `Annotated[Service, Depends("primary")]` selects a named registration. The configured context type and `BackgroundTasks` are injected by exact type. Do not supply defaults or mix injection and file markers.
- Plain `bytes` accepts a JSON string encoded as UTF-8. For arbitrary binary input use `Annotated[bytes, File(max_bytes=4096)]` or `UploadFile` (default limit 16 MiB). Files are required, keyed by exact Python name in a separate mapping, not in `args`.
- The adapter owns the seekable binary stream and supplies its size. Validation checks actual length in a worker. Handles arrive rewound; byte parameters are read eagerly. Use `async with UploadFile(stream, size=n) as upload:` around the invocation and any work that still needs it. Never trust a client filename or media type.

## Introspection and results

`describe()` returns a detached JSON object. `handler`, `async`, `params`, `injected` and optional `files` retain their existing meanings. `sources` classifies each parameter; `fields` lists payload types, accepted aliases and required flags. `schema` carries native JSON Schema constraints and defaults using Python names. `return_type` records the annotation, not a result validator. The registry adds `execution`. Treat descriptions as local diagnostics: review handler names, defaults and documentation before publishing them. Never put secrets in schema defaults.

Pydantic v1 and v2 use their own validators, encoders and schema dialects. For example, v1 may omit `null` from a nullable field schema and uses `definitions` instead of `$defs`. Model-specific coercion, unions and custom serializers follow the installed major. `to_wire` converts native results to JSON data, rejecting unsupported objects, invalid UTF-8, nonfinite floats, nesting beyond 64 levels and integers outside the MessagePack range (−2⁶³ through 2⁶⁴−1) with `SerializationError`. Use strings for integers that JavaScript must preserve beyond its safe integer range.