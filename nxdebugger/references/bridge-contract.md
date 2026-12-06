# FastAPI-to-NX Bridge Contract

Use this reference while discovering or implementing the local bridge. The repository and OpenAPI schema remain authoritative; these are required capabilities, not invented endpoint names.

## Discover first

- Find the FastAPI application, router registration, Pydantic request/response models, environment configuration, and C# runner client.
- Read the generated OpenAPI schema or `/docs` configuration when available.
- Locate the C# process that owns the live NX session and determine whether it runs in-process with NX or communicates through a local IPC mechanism.
- Reuse existing authentication, correlation IDs, timeout settings, serialization models, and error envelopes.
- Do not guess ports, routes, headers, or field names.

## Capability checklist

The bridge should expose or clearly implement these capabilities:

1. **Health** — service reachable, NX process reachable, bridge version.
2. **Context** — session, NX release, active work/display parts, units, work/display CSYS, capabilities.
3. **Inspect** — assembly tree, components, objects, geometry metadata, transforms, attributes, and selection candidates.
4. **Execute** — C# source or a repository entry point, mutation mode, timeout, correlation ID, and target context.
5. **Diagnostics** — compile output, NX exception details, UF return codes, listing-window output, logs, and attempt ID.
6. **Validate** — post-execution queries that can prove the requested predicate.
7. **Cancel/rollback** — cancellation and undo/transaction behavior where supported.

## Request discipline

Every execute request should carry:

- a unique request/correlation ID;
- target part/session identity;
- source hash or generated source;
- API strategy ID;
- read-only/dry-run/mutation mode;
- requested timeout;
- expected validation predicate.

Every response should preserve:

- request and attempt IDs;
- success versus process completion;
- structured result data;
- warnings and skipped objects;
- compile/runtime/bridge diagnostics;
- mutation summary;
- validation evidence.

If the actual bridge lacks a capability, adapt the skill to the real contract and report what cannot be guaranteed. Never simulate NX results in the FastAPI layer.
