# RimTest Redux -> DevTools translation

Argument order matters: `AreEqual(expected, actual)`.

## Structure

| RimTest Redux | DevTools |
|---|---|
| `using RimTestRedux;` | `using DevTools.Testing;` |
| `[TestSuite] internal static class X` | `[TestFixture(TestType.MainMenu)] internal class X` (**remove `static`**; default ctor is fine) |
| `[Test] public static void T()` | `[Test] public static void T()` works as is, or make it an instance method |
| `[BeforeEach]` (max one, static) | `[SetUp]` (may stay static) |
| `[AfterEach]` (max one, static, always runs) | `[TearDown]` (may stay static; runs in `finally`) |
| (none) | `[OneTimeSetUp]`, `[OneTimeTearDown]`, `[TestCase]`, `[Parameters]`, `[Retry]`, `[TestCategory]`... |
| `[ShouldThrow]` / `[ShouldThrow(typeof(E))]` | no attribute; body: `Expect.Throws<E>(() => ...)` (use `Exception` for any) |
| tests needing a live map | `[TestFixture(TestType.Playing)]` |
| log errors are captured and do not fail | logged warnings/errors **fail the test** (see `gotchas.md`) |

## Assertions

| RimTest Redux | DevTools |
|---|---|
| `Assert.That(x).Is.True()` | `Expect.IsTrue(x)` |
| `Assert.That(x).Is.False()` | `Expect.IsFalse(x)` |
| `Assert.That(x).Is.EqualTo(y)` | `Expect.AreEqual(y, x)` (uses `Equals`, RimTest used `CompareTo == 0`; cast enums/ints as before) |
| `Assert.That(x).Not.EqualTo(y)` | `Expect.AreNotEqual(y, x)` |
| `Assert.That(x).Is.GreaterThan(y)` | `Expect.GreaterThan(x, y)` |
| `Assert.That(x).Not.GreaterThan(y)` | `Expect.LessThanOrEqualTo(x, y)` |
| `Assert.That(x).Is.LessThan(y)` / `Not.LessThan(y)` | `Expect.LessThan(x, y)` / `Expect.GreaterThanOrEqualTo(x, y)` |
| `Assert.That(x).Is.BetweenInclusive(a, b)` | `Expect.GreaterThanOrEqualTo(x, a); Expect.LessThanOrEqualTo(x, b);` (no equivalent) |
| `BetweenExclusive(a, b)` | `Expect.GreaterThan(x, a); Expect.LessThan(x, b);` |
| `Assert.That(x).Is.Null()` / `Not.Null()` | `Expect.IsNull(x)` / `Expect.IsNotNull(x)` (`T : class`; nullable value types need `Expect.IsTrue(x == null)`) |
| `SameValueAs(y)` | `Expect.AreEqual(y, x)` |
| `SameReferenceAs(y)` | `Expect.ReferencesAreEqual(y, x)` |
| `Assert.ThatCollection(c).Has.Count(n)` | `Expect.AreEqual(n, c.Count())` (`System.Linq`) |
| `Assert.ThatCollection(c).Is.Empty()` / `Not.Empty()` | `Expect.IsEmpty(c)` / `Expect.IsNotEmpty(c)` (generic `IEnumerable<T>`; non-generic collections need `.Cast<object>()`) |
| `Assert.ThatCollection(c).Does.Contain(item)` | `Expect.IsTrue(c.Contains(item))` (or `Expect.Any(c, e => Equals(e, item))`) |
| `Assert.ThatCollection(c).Does.Not.Contain(item)` | `Expect.IsFalse(c.Contains(item))` or `Expect.None(c, e => Equals(e, item))` |
| `Assert.ThatFunc(() => ...).Throw()` / `Assert.ThatFunc(Action).Throw()` (also `.Does.Throw()`) | `Expect.Throws<Exception>(() => ...)` (the lambda must be a statement expression; as a standalone statement write `_ = Expect.Throws<...>(...)` for IDE0058) |
| `Assert.ThatFunc(...).Not.Throw()` (also `.Does.Not.Throw()`) | call the code directly (an exception fails the test); a block lambda's statements become the test method's body |
| `Assert.That(null-able).Is.EqualTo` on a null value | RimTest fails with "non-null required"; `Expect.AreEqual` compares nulls normally |

Features the RealisticOrbitalTrade tests use: `[TestSuite]` static class, `[Test]` static void, `[BeforeEach]`/`[AfterEach]`, `Assert.That(..).Is.True()/False()/EqualTo()/Not.GreaterThan()`, `Assert.ThatCollection(..).Has.Count()/Is.Empty()/Does.Contain()`, ad-hoc `new Pawn()`/`new Thing()`/`new ThingDef`, `MemoryStream` scribe round-trips. All are covered by the table. Because tests are `internal static`, the enclosing project's `InternalsVisibleTo` still applies unchanged.

Wholesale-conversion mechanics: make each `[TestSuite] static class` a non-static `[TestFixture(TestType.MainMenu)]` class, rename `[BeforeEach]`/`[AfterEach]`, rewrite each `Assert.*` per the tables, and keep the `[Test]` methods static or not. A mechanical rewrite of `Assert.That(a).Is.EqualTo(b)` to `Expect.AreEqual(b, a)` swaps operands.
