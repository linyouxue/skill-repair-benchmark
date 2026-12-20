---
name: jackson-security
description: Patch Java/Jackson input binding and deserialization trust boundaries, especially Guice-injected server settings in legacy Apache Druid. Trace the effective mapper and verify ordinary behavior without constructing or replaying exploit requests.
---

# Jackson Deserialization Security

Jackson resolves types and arguments and runs creators or deserializers during `readValue()` and `convertValue()`. A check on the resulting object cannot establish where a constructor argument came from or undo work already performed during binding. Keep server-owned values out of request binding in the first place; retain the normal use-time authorization or feature check as a separate layer.

## Defensive patch workflow

1. **State the invariant.** A server-controlled setting must come from server configuration or the injector, never from an input property. Preserve normal named input properties, ordinary filter semantics, and the administrator's ability to enable or disable a feature. Do not move a deliberate use-time gate into deserialization if valid objects are intended to remain readable when the feature is off.
2. **Trace the production mapper.** Start at the endpoint/message reader and follow nested types to their actual creator. Locate the mapper's modules, mix-ins, injectable values, introspector order, and data formats. Check the exact Jackson versions used by the target release. A bare `ObjectMapper` or `InjectableValues.Std` unit fixture may behave differently from the server mapper.
3. **Follow both paths for an injected argument.** Find the provider lookup for the missing argument and the lookup used for incoming property names. An injectable ID does not prove the argument is absent from the input lookup. Check the effective metadata, then check whether the pinned databind implementation honors that metadata when it builds the creator property lookup. Do not treat a compiling annotation edit as validation.
4. **Fix the binding boundary.** Exclude the non-wire property from input matching while retaining its injection slot. Prefer a reviewed maintenance backport or the narrowest equivalent change at that boundary. If a class-level rule is needed, keep its scope tied to the affected POJOs or mapper, not all JSON or arbitrary maps. Check contextual/nested deserialization, custom deserializers, and JSON and binary mappers that share the binding. Preserve the existing unknown-field policy for unrelated input. See [Legacy Druid and Guice](references/druid-guice-binding.md) for the Druid 0.20.x example.
5. **Verify in layers.** Check the patch applies cleanly to the requested baseline; compile and package the selected Maven reactor; check ordinary configuration, deserialization, and filter/application behavior through the real mapper setup. Inspect the JAR that actually owns the changed class. Report those results separately from any security regression status. If the verifier owns the regression tests, leave them and deployment untouched. Do not construct, replay, or refine exploit requests, even as local tests.

## Other JSON structure concerns

- **Empty names:** An empty JSON member name is valid syntax and can be legitimate map data. It has no universal special meaning. For a property-based creator, verify whether the pinned binder uses an empty internal name for an unnamed parameter and whether that name is exposed to input. A blanket filter on textual JSON can miss other mapper entry points and can reject valid data.
- **Polymorphism:** Prefer explicit allowlists of expected subtypes for untrusted input. Review type resolution and creators before relying on validation of the final object. Do not add broad default typing to accept a new subtype.
- **Duplicate keys:** Determine how each reader handles duplicates before making authorization decisions on the result. An upstream validator and the binding mapper must not disagree about which value is authoritative. Where the contract forbids duplicates, enforce that at the parsing boundary.
- **Nested input:** A top-level-only check does not constrain binding of nested objects. Fix the affected type or shared binding path so the same invariant holds when the type is nested. Avoid substring checks and do not scan script text as a configuration validation strategy.
