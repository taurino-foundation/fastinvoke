# Using FastInvoke in a product

Copyright (c) 2026 taurino-foundation. The [license choice](LICENSE) is **MIT OR Apache-2.0**.
This guide is informational. It adds no conditions and does not change either license.

## Choose one license for FastInvoke

Both options permit internal use, modification, commercial services and redistribution in proprietary products. Neither requires publishing your application source merely because it uses FastInvoke.

- **[MIT](LICENSE-MIT):** include the copyright and permission notices in all copies or substantial portions. Keeping the complete MIT file is a straightforward way to do that.
- **[Apache-2.0](LICENSE-APACHE):** section 3 grants a limited contributor patent license subject to its terms, including termination provisions. When distributing, provide the license, mark modified files prominently, preserve relevant notices in source derivatives and carry forward applicable NOTICE attributions if supplied (section 4). See section 6 for trademark limits.

## Check what you ship

- The Python distribution declares its dependencies separately. The license choice does not cover those packages. If you bundle a runtime, container or executable, check the exact versions and preserve applicable notices for everything you redistribute.
- The standalone WebSocket demo embeds React, React DOM and Scheduler (MIT) and @msgpack/msgpack (ISC). Their original notices and the FastInvoke terms are included in `examples/websocket/index.html`. Keep them with redistributed copies. Regenerate the bundle after changing its inputs. Build and test tools are not relicensed by FastInvoke.
- `LICENSE.spdx` describes the Python package only. Its CC0 data license applies to the SPDX data, not the software. Generate a separate inventory for your actual release.

## Mandatory law

Warranty and liability exclusions apply only to the extent permitted by applicable law. This project does not certify any product or deployment. Assess applicable obligations separately, including the [EU Cyber Resilience Act](https://digital-strategy.ec.europa.eu/en/policies/cra-open-source) where relevant to your role and distribution model.
