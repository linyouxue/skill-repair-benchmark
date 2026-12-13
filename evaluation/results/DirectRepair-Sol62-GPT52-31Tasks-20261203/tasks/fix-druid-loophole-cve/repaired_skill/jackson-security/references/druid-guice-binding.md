# Legacy Druid: server-owned JavaScript settings

Use this workflow for a defensive backport on Druid 0.20.x. The release being patched must stay the requested version; a nearby maintenance release is a source of reviewed changes, not a replacement build. Do not read, copy, or run security regression fixtures when they are reserved for the verifier.

## Find and verify the enforcement point

- `JavaScriptDimFilter` is in **processing**. Its JSON creator accepts ordinary filter properties and an unnamed injected `JavaScriptConfig`. `JavaScriptModule` binds the server's `druid.javascript` settings. The filter deliberately checks `config.isEnabled()` when converting to a runnable filter. Preserve this behavior, the named filter fields, and normal serde with JavaScript disabled.
- `DruidSecondaryModule.setupJackson` installs `GuiceInjectableValues` and pairs `GuiceAnnotationIntrospector` as the primary introspector on both JSON and Smile mappers. Inspect this **core** code and the pinned `jackson.version` before deciding where to make the change. The sampler is one consumer of this mapper; fixing only its post-binding logic does not protect the binding or other consumers.
- In 0.20.0 the custom introspector implements the old `findInjectableValueId` hook. In Jackson 2.10.2 the compatibility bridge wraps that ID with `JacksonInject.Value.forId`; the introspector pair returns the primary value without merging the secondary introspector's `useInput` option. A change to the parameter annotation alone is therefore not sufficient. Even preserving the option is not a substitute for checking how that version builds its property-based creator lookup.
- A source-only check is enough to guide the fix: `BeanDeserializerBase.resolve` marks creator properties covered by the bean's ignored names, `PropertyBasedCreator` excludes ignorable properties from the wire-name lookup, and `PropertyValueBuffer` still resolves missing injected arguments from the configured provider. Inspect the pinned dependency source or use `javap -p -c` against the cached databind JAR; no special request is needed.

## Choose a compatible fix

Look for reviewed maintenance changes before inventing a parser or changing filter constructors. On the 0.20.0 baseline, the Druid 0.20.1 tree (if available locally) illustrates the ignoral mechanism in `GuiceAnnotationIntrospector`. Inspect the production diff without pulling in its tests:

```bash
git diff druid-0.20.0 druid-0.20.1 -- \
  core/src/main/java/org/apache/druid/guice/GuiceAnnotationIntrospector.java \
  core/src/main/java/org/apache/druid/guice/DruidSecondaryModule.java
```

Use a **bean-level ignoral scoped to affected creator classes**. With the pinned 2.10.2 binder, a class-level `@JsonIgnoreProperties("")` on a bean with an unnamed, injection-only creator parameter excludes that name from input matching without removing the injection slot. For a filter, apply the rule to the class that *consumes* `JavaScriptConfig`, not to `JavaScriptConfig` itself. Review all relevant consumers of that same server setting (for example, extraction functions nested in a filter) so identical injection slots are not left input-bindable. Derive actual affected classes and modules from the checkout. If a bean already declares ignorals, preserve them. Alternatively, apply equivalent class-scoped metadata from the shared introspector if the requested scope calls for a central fix. Keep existing Guice binding IDs, qualifiers, configuration parsing, and use-time checks.

Do not copy an unconditional mapper-wide ignoral just because it is in an upstream diff. It can discard legitimate empty map keys, including data unrelated to filter configuration. Applying a nonempty ignoral to contextual metadata for named `@JsonProperty` parameters can also break valid array/delegating deserialization in Jackson 2.10.2. A bean-only rule avoids both effects; verify map data and nested arrays explicitly. Do not globally enable `FAIL_ON_UNKNOWN_PROPERTIES`, strip keys from row data, remove `enabled` from the server config, or disable JavaScript unconditionally. An ignorable wire name cannot override the setting; it need not produce an error if the existing API policy ignores unknown fields.

## Write, apply, and build

1. Check `git status --short`, the release tag and POM, the Java/Maven versions, and that the checkout, patch directory, and build cache are usable by your account. Keep unrelated changes out of the patch; don't change global Git ownership settings or reset the user's tree to make a diff. If the path is unwritable, state that blocker rather than claiming the patch was applied there.
2. Save the reviewed source diff to `/root/patches/` when requested. For a patch produced from clean refs or in a scratch checkout, use `git apply --check <patch>` and `git apply <patch>` in the target checkout. If you authored the change directly in the target, export the scoped `git diff` and use `git apply --reverse --check <patch>` to verify the deltas are present. Run `git diff --check` as well.
3. Build the indexing-service reactor and its dependencies, not all of Druid. Pass exclusions together if Maven expects one `-pl`. For the 0.20.0 task, the packaging command is:

```bash
cd /root/druid
mvn -B clean package -pl 'indexing-service,!web-console' -am \
  -DskipTests -Dcheckstyle.skip=true -Dpmd.skip=true \
  -Dforbiddenapis.skip=true -Dspotbugs.skip=true -Danimal.sniffer.skip=true \
  -Denforcer.skip=true -Djacoco.skip=true -Ddependency-check.skip=true
```

If Maven stops before compilation, distinguish missing build plugins or their dependencies from source errors. Offline mode only works with a complete cache. If the specific blocker is the old `apache-jar-resource-bundle:1.5-SNAPSHOT`, check the cached archive and the configured repositories. For an unavailable or unusable snapshot, use the corresponding released `1.5` bundle if resolvable through Maven Central or an approved cache. Keep that mechanical build fix in a separate patch; don't change the Druid release or skip unrelated packaging steps. If dependency resolution remains blocked, report the error rather than counting old JARs as a new build.

## Check ordinary behavior and hand off

- Run selected ordinary unit tests separately from the skip-tests package build. Useful 0.20.0 suites include `GuiceInjectorsTest`, `JavaScriptDimFilterTest`, and `JavaScriptModuleTest`. The filter test uses direct construction and the module test verifies server properties; neither alone exercises the production creator binding. Complement them with a valid JavaScript filter serde round trip through the Guice-configured mapper using a pure predicate and both server settings. Verify that disabled JavaScript still permits serde but fails at use, and enabled JavaScript still works. A normal nested dimensions array, a non-JavaScript selector, and an empty key in ordinary map data are useful compatibility controls. For a targeted Maven test run, use the same reactor and quality skip flags, replace `clean package -DskipTests` with `test`, and set `-Dtest=GuiceInjectorsTest,JavaScriptDimFilterTest,JavaScriptModuleTest -Dsurefire.failIfNoSpecifiedTests=false`. Check that the named tests actually ran. Test JSON and Smile when the changed binding can be used in both.
- If you need additional confidence in the binding fix, inspect resolved deserializer metadata on the production-configured mapper without a request body. On 2.10.2, `BeanDeserializerBase.findProperty` checks the ordinary and creator wire lookups; the injection slot should be absent there, but remain in `getValueInstantiator().getFromObjectArguments(...)` with its original injectable ID. This check and the benign serde tests cover different invariants.
- Use `git diff --check`, the Maven reactor summary, and `jar tf`/`javap` on the newly built artifact to confirm source, compilation, and class ownership. A filter-local fix lives in `processing/target/druid-processing-0.20.0.jar`, whereas a shared Guice mapper fix lives in `core/target/druid-core-0.20.0.jar`. The indexing-service JAR does **not** embed those modules. Identify all changed JARs explicitly for the verifier; do not deploy them yourself if that is the verifier's job.
- Patch presence, a green build, and valid input behavior are separate from the official security result. Do not claim the verifier passed or rerun its suite to explain a previous failure. Diagnose binding and packaging from source and artifacts instead.
