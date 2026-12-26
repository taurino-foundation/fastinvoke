# Client schema implementation plan

**Goal:** One optional runtime contract for plain JavaScript and inferred TypeScript calls.

**Architecture:** Validate application data inside the existing invoker. Keep host validation,
JSON limits, routing, cancellation and the transport extension point intact.

- [x] Pin wrong scalar, wrong arguments, unknown commands, malformed replies, nested paths and cancellation in `packages/fastinvoke/test/client.test.mjs`. Check inference and rejected calls in `test/types.ts`.
- [x] Implement native schemas in `src/schema.ts` and command contracts in `src/contracts.ts`. Integrate through `src/invoke.ts` and `src/index.ts` without adding runtime dependencies. External validators must not leak details on failure.
- [x] Run `npm --prefix packages/fastinvoke test`, the Python contract, both JS examples and browser checks. Document the boundary in the package guide and ADR. Pack and install into a fresh consumer to check public declarations and ESM.
