# Transport and migration

Change `from funcinvoke import ...` to `from fastinvoke import ...`. This distribution does not install a compatibility package. Replace `cmd`, `callback`, `error`, `payload` with `method`, `result_id`, `error_id`, `args` respectively. Input accepts either spelling per field but rejects duplicate aliases and extra envelope keys. `options` is optional JSON, not execution configuration. IDs are strict integers 0 through 4294967295. `args` is a string-keyed object or null. Use strings for integers that JavaScript cannot represent exactly. Apply byte and upload limits **before** decoding. Never deserialize pickle from a client.

```python
request = InvokeRequest.from_any(decoded)  # handle ValidationError here, without routing
response = await registry.dispatch(request, files=uploads)
try:
    callback = request.result_id if response.ok else request.error_id
    await send(callback, response.to_bytes())
finally:
    await response.run_background()
```

Keep caller-owned uploads open through the drain. The queue is sequential and stops on failure. The response detaches the callback before awaiting it. Background and after-hook exceptions are logged by class, never retroactively returned. No persistence or delivery guarantee. External cancellation propagates. Run the drain in the dispatch task for task-affine resources.

`{ok:true,data:JSON}` resolves. `{ok:false,data:{name,message,code,details,cause?,errors?}}` rejects. JSON (`model_dump(mode="json")`) and MessagePack (`to_bytes()`) carry data, not JS prototypes or Python tracebacks. A client creates its own stack. `CommandException(code, message, details)` is an explicit **public** disclosure; neither key redaction nor truncation detects every secret. Do not pass private values. `registry.map_error(ExceptionType, mapper)` lets a trusted Python mapper return a public CommandException; matching follows MRO. Broken mappers fall back to INTERNAL_ERROR. Debug logging does not authorize remote disclosure.

Catch `FastInvokeError` for library errors. Configuration and registration errors belong at startup. Dependency graph errors belong in the host, not the payload. Unknown commands use NO_HANDLER; malformed arguments use INVALID_PARAMS or VALIDATION_ERROR. Uploads use FILE_REQUIRED, INVALID_FILE or FILE_TOO_LARGE. Dependency failures map to DEPENDENCY_ERROR, ordinary handler failures to EXECUTION_ERROR. Resource, worker, serialization, timeout and capacity subclasses have additional machine codes declared in `exceptions/`. Never switch on English messages. Independent grouped failures can become AggregateError. A host timeout does not imply a running worker stopped.