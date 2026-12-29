# Third-Party Licenses & Software Inventory

- **Project:** `201miles-chat`
- **Organization:** [open201miles](https://github.com/open201miles)
- **Author / Maintainer:** Lukas Geiger (`kontakt@lukas-geiger-ai.de`)
- **Audit Date:** 2026-11-01
- **License Compliance Status:** VERIFIED (100% Permissive / OSI-Approved / Zero-Copyleft / RunAsInvoker Non-Elevation)

---

## 1. Executive Summary

`201miles-chat` is a sovereign, backend-agnostic chat orchestration library for local-first agent systems. It adheres to strict zero-egress, local-first runtime principles. The core package has minimal third-party dependencies to maximize embeddability, avoid version pinning conflicts, and eliminate security supply-chain risks.

All third-party libraries incorporated or referenced conform to permissive open-source licenses compatible with the project's primary **MIT License**.

---

## 2. Production Runtime Dependencies

The core library requires only one external HTTP client library for communicating with local or remote model endpoints:

| Package | Version Range | License | Author / Organization | Purpose & Usage |
|---------|---------------|---------|-----------------------|-----------------|
| `httpx` | `>=0.27` | BSD-3-Clause | Encode OSS Ltd. | Asynchronous and synchronous HTTP transport for Ollama, OpenAI REST, and Anthropic backends |

---

## 3. Optional Feature Dependencies

Optional dependencies are installed only when specific capabilities (e.g. web search or HTML content extraction) are enabled:

| Package | Group | Version Range | License | Purpose & Usage |
|---------|-------|---------------|---------|-----------------|
| `duckduckgo-search` | `search` | `>=6.0` | MIT | Privacy-respecting web search provider for tool calling |
| `lxml` | `html` | `>=5.0` | BSD-3-Clause / ZPL 2.1 | Fast, robust HTML parsing and plain-text extraction for web fetching tools |

---

## 4. Test, Build & Quality Assurance Dependencies

Development, testing, and continuous integration dependencies are never distributed in runtime wheels:

| Package | Group | Version Range | License | Purpose & Usage |
|---------|-------|---------------|---------|-----------------|
| `setuptools` | `build-system` | `>=77` | MIT | PEP 517 / PEP 621 build backend |
| `build` | `dev` | `>=1.2` | MIT | Standard PEP 517 package builder |
| `pytest` | `test` / `dev` | `>=8.0` | MIT | Unit and integration test runner |
| `pytest-asyncio` | `test` / `dev` | `>=0.23` | Apache-2.0 | Asyncio event loop orchestration for pytest |
| `ruff` | `dev` | `>=0.11` | MIT / Apache-2.0 | High-performance Python linter and bytecode validator |

---

## 5. Python Standard Library Usage

The bulk of `201miles-chat` capabilities are built exclusively on the standard library under the **Python Software Foundation (PSF) License**:

- `asyncio`: Asynchronous turn serialization and cooperative scheduling.
- `sqlite3`: Durable session storage with Write-Ahead Logging (WAL) and ACID guarantees.
- `json` & `re`: Schema validation, prompt formatting, and tool-call payload parsing.
- `ipaddress`: SSRF protection, IP parsing, and loopback/private subnet boundary filtering.
- `subprocess`: Non-blocking sandboxed process execution for allowlisted utilities.
- `urllib.parse`: RFC-compliant URL component analysis and credential stripping.

---

## 6. Runtime Governance & Compliance Invariants

`201miles-chat` enforces ten verifiable governance and runtime safety invariants:

| Identifier | Invariant Name | Architectural Guarantee |
|------------|----------------|-------------------------|
| **INV-LOCAL-01** | **100% Local-First & Zero-Egress** | Core operation requires zero external network calls; local models (Ollama, LM Studio) run entirely on-device without telemetry. |
| **INV-UNPRIV-02** | **Unprivileged RunAsInvoker** | Runs strictly in user-mode with standard OS permissions; elevation/admin rights are never requested or required. |
| **INV-LOOPBACK-03** | **Loopback-Only IPC** | Local model backend communication is restricted to `127.0.0.1` and `localhost` by default. |
| **INV-SSRF-04** | **Anti-SSRF Protection** | Outbound HTTP tools block private RFC-1918 subnets, link-local addresses, cloud metadata services, and credentials in URLs. |
| **INV-POLICY-05** | **Dual-Mode Security Perimeter** | Hard separation between Safe Mode (read-only, bounded allowlists) and Full Mode (explicit opt-in). |
| **INV-ISOLATION-06** | **Per-Chat Turn Serialization** | Per-chat asyncio mutex guarantees strictly serialized execution turns per `chat_id`, preventing race conditions. |
| **INV-BOUNDED-07** | **Bounded Tool Loop Ceilings** | Enforced ceiling of max 16 tool calls per turn and bounded autonomous rounds to prevent runaway agent loops. |
| **INV-OFFLOAD-08** | **Offloaded Synchronous Dispatch** | Synchronous tool handlers execute in worker threads via `asyncio.to_thread`, keeping the event loop responsive. |
| **INV-FAILCLOSED-09** | **Fail-Closed Mode Coercion** | All mode arguments undergo strict validation via `as_mode()`; unknown or misspelled strings raise fatal `ValueError`. |
| **INV-SLA-10** | **48h Security Response Target** | Aim: respond to vulnerability reports within 48 hours via [SECURITY.md](SECURITY.md) and private GitHub security advisories. |

---

## 7. License Text Summaries

### MIT License
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

### BSD-3-Clause License
Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

### Apache License 2.0
Licensed under the Apache License, Version 2.0. You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0.
