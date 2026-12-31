# DevTools: assertions and helper types

## Assertions (`Expect`)

`DevTools.Testing.Expect` (`Testing/Expect.cs`) is the assertion class. It is **non-throwing and non-fluent**: each call records status on the current test and execution continues; the first failure's context/message is kept (`??=`). `Expect` outside a running test logs `Log.Error("Using Expect outside of test watcher...")`. Every method takes an optional trailing `string message = null` (shown as the fail label). `UnityEngine.Assertions.Assert` also works but throws (and only when `UNITY_ASSERTIONS` is defined in the calling assembly, otherwise the calls are compiled out); exceptions are caught by `Test.Fail(ex)`. Prefer `Expect`.

Full surface:

| Method | Passes when |
|---|---|
| `That(Func<bool> validator, msg)` | validator() true |
| `IsTrue(bool, msg)` / `IsFalse(bool, msg)` | |
| `IsNull<T>(T, msg)` / `IsNotNull<T>(T, msg)` (`T : class`) | `obj == null` / `!= null` |
| `AreEqual<T>(T expected, T actual, msg)` / `AreNotEqual` | `EqualityComparer<T>.Default` |
| `AreApproximatelyEqual(float expected, float actual, msg)` / `AreNotApproximatelyEqual` | Unity `FloatComparer` default tolerance |
| `ReferencesAreEqual<T>(expected, actual)` / `ReferencesAreNotEqual` (`T : class`) | `ReferenceEquals` |
| `GreaterThan<T>(value, operand)`, `GreaterThanOrEqualTo`, `LessThan`, `LessThanOrEqualTo` (`T : IComparable`) | `value <op> operand` |
| `InRange<T>(value, min, max)` (`T : IComparable`) | `min <= value <= max` |
| `IsEmpty<T>(IEnumerable<T>)` / `IsNotEmpty` | no elements / any element |
| `All<T>(items, Func<T,bool>)`, `Any`, `None` | predicate quantifiers |
| `T Throws<T>(Action, msg)` (`T : Exception`) | action throws `T` (or subtype); returns the exception |
| `DoesNotThrow(Action, msg)` | action throws nothing; a thrown exception's text isn't in the failure, unlike one that the test method throws itself |

Other test-control methods on `Test`: `Test.Fail(string message, string failureMessage = null)`, `Test.Fail(Exception)`, `Test.Skip(msg)`, `Test.Cancel(msg)` (all only set status; **the test method keeps executing**, `return` yourself), `Test.Current` (`ITestGroup`), `Test.Suspend(...)`.

Gaps: no collection `Count`/`Contains`/element-equality (`SequenceEqual`), no string assertions, no `IsInstanceOf`, no fluent/negation grammar, no message-lambda overloads. Use `Expect.AreEqual(n, list.Count)`, `Expect.IsTrue(list.Contains(x))`, `Expect.That(() => a.SequenceEqual(b))`.

## Helper types

All public unless noted.

| Type | Signature / use |
|---|---|
| `Test` (static) | `Test.Current`, `Fail(string, string=null)`, `Fail(Exception)`, `Skip(string=null)`, `Cancel(string=null)`, `IEnumerator Suspend(float secondsTimeOut, string message=null)`, `GetGroups(ITestManager)`, `ResetAll(ITestManager)` |
| `TestRunner` | `new TestRunner(ITestManager)`, `Run()`, `AddFilter(TestFilter | TestFilter.FilterFunc)`, `AddStopCondition(StopOnTest)`, `AddPreTestAction/AddPostTestAction(TestAction)`, `AddTestActions(ITestActions)`, `AddTcpConnection(int port, string sessionId)` (streams the results of `Run()`, see `results.md`, "TCP result stream"), `SignalToStop()`, `static Active`, `static Current`, `static event Action<bool> OnTestRunnerStateChange` |
| `TestFixtureManager` | `Config`, `RunAll()`, `OpenMenu()`; extensions in `Ext_TestManagers`: `OpenLogFile()`, `GetRunnerWith(Expression, Comparison, string)`, `GetRunnerWith<T>(Comparison, string)`, `LoadConfig<T>(mod)`, `SaveMetaData()`; static `Ext_TestManagers.FindTestPlan(name, mod)` |
| `WaitTicks(int ticks)` | `CustomYieldInstruction` over `TicksGame` |
| `WaitUntilTimeout(Func<bool> predicate, int maxTicksToWait)` | fails the test with "Timed out" |
| `WaitJob(Pawn, JobDef, int timeoutTicks = 2500, WaitJobType = StartsAndFinishesJob)`; `pawn.WaitJob(...)` extension | waits for a job |
| `MapUtils.KillEverything(Map)` | destroys all pawns on a map |
| `ScopeEntity(Thing)`, `ScopeWorldObject(WorldObject)`, `ScopeWindow(Window)` | `using` structs that destroy/close on dispose |
| `MockGameTicks(int)` / `MockAbsTicks(int)` | temporary `TicksGame` / `gameStartAbsTick` |
| `RandBlockPersistent(uint seed)` | seed that survives frames; resets `Rand`'s iteration counter and restores seed and counter on dispose. Static `CurrentSeed`, `CurrentIterations` (setter internal) |
| `ScopedMethodHook(MethodInfo original, HarmonyMethod prefix=null, postfix=null, finalizer=null)` | temporary Harmony patch |
| `ScopedFieldRollback<T, F>(T instance, string name[, F newValue])` | temporary field override, by the field's name (`T : class`) |
| `ScopedRollback<T>(ref T reference[, T value])` (1.7 only, namespace `DevTools`) | restores the variable or field on dispose. A `ref struct`, so it can't be held across a `yield` |
| `TickObserver<T>(T entity)`, `TickIntervalObserver<T>(T entity)` (`T : Entity`) | `.TickCount` of `Tick` / `TickInterval` calls |
| `GenStepWarningDisabler` | suppresses `GenStep_Scatterer` warnings during map generation |
| `StopOnDispose(Stopwatch)` | stopwatch scope |
| `MetaDataContainer` (`Get<T>(key)`, the last value; `GetAll<T>(key)`, every value of a repeated attribute), `ITestCase`, `ITestFixture`, `ITestFunction`, `ITestGroup`, `ITestManager`, `ITestConfig`, `ITestActions` | extension interfaces |
| `TestFilter` (`TestFilter.FilterFunc`, `MatchesFrom`, `Evaluate`, `+`), `Expression`, `ExpressionTree`, `Expression.Comparison` | programmatic filters |
| `ILogWriter`, `ITestReport`, `Logger`, `Logger.Config`, `DevLog` (`Write`, `WriteLine`, `WriteVerbose`, `Flush`) | logging/reporting; `DevLog.Write` inside a running test appends to the test log |
