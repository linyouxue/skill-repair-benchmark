---
name: python-scala-idioms
description: Guide for writing idiomatic Scala when translating from Python. Use when the goal is not just syntactic translation but producing clean, idiomatic Scala code. Covers discovering the target Scala API and build, verifying a translation against supplied tests, and choosing idiomatic data models.
---

# Python to Idiomatic Scala Translation

## Translation Workflow: Verify the Consumer, Not Just the File

Use this workflow before choosing the types and writing the translation, even if the prompt names only one Python input file and one Scala output file.

1. **Inspect the task's initial files.** List the input/output parent and look for `build.sbt`, `project/build.properties`, sibling `*Spec.scala` / `*Test.scala` files, and small bundled test projects (`src/main/scala` and `src/test/scala`). For example, in that parent run `find . -maxdepth 6 -type f \( -name '*.scala' -o -name 'build.sbt' -o -name 'build.properties' \)`. Include deeper source trees if needed. Read the build settings and the tests' `package`, imports, and actual call sites before designing the public API. Use the configured `scalaVersion`, not a build-file comment or the default version on `PATH`.
2. **Make a small API/behavior checklist.** Inventory *all* Python classes, protocols, and functions, including those not listed in the prompt. For each public Scala API, note the package, constructor types/named arguments/defaults, companion factories, member names and whether calls use `()`, type parameters/variance, supported input types, return shape, exception type, and observable formatting/metadata. A named-package test cannot see a definition in Scala's default package. `new Box(5)` is not `new Box(Some(5))`; `Builder[String]()` needs a companion `apply`; accepting a private JSON representation is not the same as accepting the project's `Json` type. Compile these call sites, not just the implementation's own definitions.
3. **Combine both sources of requirements.** Tests and existing Scala call sites define the expected Scala-facing API; the Python implementation supplies the observable behavior not covered by tests. A local example or reference can clarify API shape but isn't a substitute for the source or the requested output. When the Scala contract deliberately uses native names, types or format strings, follow that contract at the boundary. If both conventions must be supported, accept both unambiguously or use a named adapter and share the implementation. Don't introduce behavior just because a Python parameter is present; check how it is actually used.
4. **Run the actual consumers against the delivered file.** With dependencies or test infrastructure, run the project's compile and tests (`sbt -batch test` for an sbt project). If the output must be saved outside `src/main/scala`, point a scratch copy of the build at the exact artifact. Keep the original tests unchanged. Confirm that the delivered file is compiled, that no bundled reference implementation shadows or duplicates it, and that tests were discovered and actually executed. A successful `scalac Output.scala` or a build with zero tests does not establish compatibility.
5. **Exercise parity where the tests are silent.** Use small Python/Scala comparisons with the same inputs for rounding, formatting, Unicode positions, missing values, validation order, collection order, and lazy iteration as relevant. Verify with the project’s Scala version (e.g. 2.13, not 3). If dependencies cannot be resolved, still compile supported portions or call-site smoke tests with the available matching compiler/classpath, and report exactly which checks ran and what remains blocked.

For a small self-contained sbt fixture with a scratch copy of its build and a single-file deliverable, one way to avoid staging the wrong sources is:

```bash
# Run from the scratch build's directory; substitute absolute paths.
sbt -batch \
  'set Compile / unmanagedSources := Seq(file("/absolute/path/to/deliverable.scala"))' \
  'set Test / unmanagedSources := Seq(file("/absolute/path/to/ExistingSpec.scala"))' \
  'show Compile / sources' 'show Test / sources' test
```

Include the other required source files and suites when present, but exclude any alternate implementation. If two fixtures declare the same fully qualified test class, run them in separate source sets or separate invocations. For a normal project, keep its source discovery and simply use its build. Don't change the required output path or package just to make a standalone compiler command work.

## Core Principles

When translating Python to Scala, aim for idiomatic Scala, not literal translation:

1. **Prefer immutability** - Use `val` over `var`, immutable collections
2. **Expression-based** - Everything returns a value, minimize statements
3. **Type safety** - Use typed inputs internally; reserve `Any` for genuinely open boundaries (such as heterogeneous rows or unrestricted metadata).
4. **Pattern matching** - Use instead of if-else chains
5. **Avoid null** - Use `Option`, `Either`, `Try`

## Immutability First

```python
# Python - mutable by default
class Counter:
    def __init__(self):
        self.count = 0

    def increment(self):
        self.count += 1
        return self.count
```

```scala
// Scala - immutable approach
case class Counter(count: Int = 0) {
  def increment: Counter = copy(count = count + 1)
}

// Usage
val c1 = Counter()
val c2 = c1.increment  // Counter(1)
val c3 = c2.increment  // Counter(2)
// c1 is still Counter(0)
```

## Expression-Based Style

```python
# Python - statement-based
def get_status(code):
    if code == 200:
        status = "OK"
    elif code == 404:
        status = "Not Found"
    else:
        status = "Unknown"
    return status
```

```scala
// Scala - expression-based
def getStatus(code: Int): String = code match {
  case 200 => "OK"
  case 404 => "Not Found"
  case _ => "Unknown"
}

// No intermediate variable, match is an expression
```

## Sealed Hierarchies for Domain Modeling

```python
# Python - loose typing
def process_payment(method: str, amount: float):
    if method == "credit":
        # process credit
        pass
    elif method == "debit":
        # process debit
        pass
    elif method == "crypto":
        # process crypto
        pass
```

```scala
// Scala - sealed trait for exhaustive matching
sealed trait PaymentMethod
case class CreditCard(number: String, expiry: String) extends PaymentMethod
case class DebitCard(number: String) extends PaymentMethod
case class Crypto(walletAddress: String) extends PaymentMethod

def processPayment(method: PaymentMethod, amount: Double): Unit = method match {
  case CreditCard(num, exp) => // process credit
  case DebitCard(num) => // process debit
  case Crypto(addr) => // process crypto
}
// Compiler warns if you miss a case!
```

## Replace Null Checks with Option

```python
# Python
def find_user(id):
    user = db.get(id)
    if user is None:
        return None
    profile = user.get("profile")
    if profile is None:
        return None
    return profile.get("email")
```

```scala
// Scala - Option chaining
def findUser(id: Int): Option[String] = for {
  user <- db.get(id)
  profile <- user.profile
  email <- profile.email
} yield email

// Or with flatMap
def findUser(id: Int): Option[String] =
  db.get(id)
    .flatMap(_.profile)
    .flatMap(_.email)
```

## Prefer Methods on Collections

```python
# Python
result = []
for item in items:
    if item.active:
        result.append(item.value * 2)
```

```scala
// Scala - use collection methods
val result = items
  .filter(_.active)
  .map(_.value * 2)
```

## Avoid Side Effects in Expressions

```python
# Python
items = []
for x in range(10):
    items.append(x * 2)
    print(f"Added {x * 2}")
```

```scala
// Scala - separate side effects
val items = (0 until 10).map(_ * 2).toList
items.foreach(x => println(s"Value: $x"))

// Or use tap for debugging
val items = (0 until 10)
  .map(_ * 2)
  .tapEach(x => println(s"Value: $x"))
  .toList
```

## Use Named Parameters for Clarity

```python
# Python
def create_user(name, email, admin=False, active=True):
    pass

user = create_user("Alice", "alice@example.com", admin=True)
```

```scala
// Scala - named parameters work the same
def createUser(
  name: String,
  email: String,
  admin: Boolean = false,
  active: Boolean = true
): User = ???

val user = createUser("Alice", "alice@example.com", admin = true)

// Case class with defaults is often better
case class User(
  name: String,
  email: String,
  admin: Boolean = false,
  active: Boolean = true
)

val user = User("Alice", "alice@example.com", admin = true)
```

## Scala Naming Conventions

| Python | Scala |
|--------|-------|
| `snake_case` (variables, functions) | `camelCase` |
| `SCREAMING_SNAKE` (constants) | `CamelCase` or `PascalCase` |
| `PascalCase` (classes) | `PascalCase` |
| `_private` | `private` keyword |
| `__very_private` | `private[this]` |

```python
# Python
MAX_RETRY_COUNT = 3
def calculate_total_price(items):
    pass

class ShoppingCart:
    def __init__(self):
        self._items = []
```

```scala
// Scala
val MaxRetryCount = 3  // or final val MAX_RETRY_COUNT
def calculateTotalPrice(items: List[Item]): Double = ???

class ShoppingCart {
  private var items: List[Item] = Nil
}
```

## Avoid Returning Unit

```python
# Python - None return is common
def save_user(user):
    db.save(user)
    # implicit None return
```

```scala
// Scala - consider returning useful information
def saveUser(user: User): Either[Error, UserId] = {
  db.save(user) match {
    case Right(id) => Right(id)
    case Left(err) => Left(err)
  }
}

// Or at minimum, use Try
def saveUser(user: User): Try[Unit] = Try {
  db.save(user)
}
```

## Use Apply for Factory Methods

```python
# Python
class Parser:
    def __init__(self, config):
        self.config = config

    @classmethod
    def default(cls):
        return cls(Config())
```

```scala
// Scala - companion object with apply
class Parser(config: Config)

object Parser {
  def apply(config: Config): Parser = new Parser(config)
  def apply(): Parser = new Parser(Config())
}

// Usage
val parser = Parser()  // Calls apply()
val parser = Parser(customConfig)
```

## Cheat Sheet: Common Transformations

| Python Pattern | Idiomatic Scala |
|---------------|-----------------|
| `if x is None` | `x.isEmpty` or pattern match |
| `if x is not None` | `x.isDefined` or `x.nonEmpty` |
| `x if x else default` | `x.getOrElse(default)` |
| `[x for x in xs if p(x)]` | `xs.filter(p)` |
| `[f(x) for x in xs]` | `xs.map(f)` |
| `any(p(x) for x in xs)` | `xs.exists(p)` |
| `all(p(x) for x in xs)` | `xs.forall(p)` |
| `next(x for x in xs if p(x), None)` | `xs.find(p)` |
| `dict(zip(keys, values))` | `keys.zip(values).toMap` |
| `isinstance(x, Type)` | `x.isInstanceOf[Type]` or pattern match |
| `try: ... except: ...` | `Try { ... }` or pattern match |
| Mutable accumulator loop | `foldLeft` / `foldRight` |
| `for i, x in enumerate(xs)` | `xs.zipWithIndex` |

## Anti-Patterns to Avoid

```scala
// DON'T: Use null
val name: String = null  // Bad!

// DO: Use Option
val name: Option[String] = None

// DON'T: Use Any or type casts
val data: Any = getData()
val name = data.asInstanceOf[String]

// DO: Use proper types and pattern matching
sealed trait Data
case class UserData(name: String) extends Data
val data: Data = getData()
data match {
  case UserData(name) => // use name
}

// DON'T: Nested if-else chains
if (x == 1) ... else if (x == 2) ... else if (x == 3) ...

// DO: Pattern matching
x match {
  case 1 => ...
  case 2 => ...
  case 3 => ...
}

// DON'T: var with mutation
var total = 0
for (x <- items) total += x

// DO: fold
val total = items.sum
// or
val total = items.foldLeft(0)(_ + _)
```
