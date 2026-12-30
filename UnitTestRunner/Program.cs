// Program.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

// Runs the xunit tests of an assembly in this process, for scripts/run_unit_tests.sh, which starts it with
// scripts/run_on_game_runtime.sh: 'dotnet test' can't run tests on the game's runtime.
//
// Arguments: <assembly> [<filter>]
// - <assembly>: the file name of the test assembly. It and what it needs, xunit's own assemblies included, have to
//   be in this program's folder.
// - <filter>: run only the tests whose full name (namespace, class and method) contains it, in any letter case, as
//   'dotnet test --filter FullyQualifiedName~<filter>' does.
//
// Exits with 0 if no test failed, also if there was none to run, with 1 if one did, and with 2 on a usage error.

using Xunit.Runners;

if (args.Length is not (1 or 2))
{
    Console.Error.WriteLine("Usage: UnitTestRunner <assembly> [<filter>]");
    return 2;
}

var path = Path.Combine(AppContext.BaseDirectory, args[0]);
if (!File.Exists(path))
{
    Console.Error.WriteLine($"No such file: {path}");
    return 2;
}

var output = new Lock();
var errors = 0;
using var completed = new ManualResetEventSlim();
ExecutionCompleteInfo? result = null;

using (var runner = AssemblyRunner.WithoutAppDomain(path))
{
    if (args.Length == 2)
    {
        runner.TestCaseFilter = test =>
            $"{test.TestMethod.TestClass.Class.Name}.{test.TestMethod.Method.Name}".Contains(
                args[1],
                StringComparison.OrdinalIgnoreCase
            );
    }
    runner.OnTestFailed = test =>
        Print(
            $"Failed {test.TestDisplayName}",
            $"{test.ExceptionType}: {test.ExceptionMessage}",
            test.ExceptionStackTrace,
            test.Output
        );
    runner.OnTestSkipped = test => Print($"Skipped {test.TestDisplayName}: {test.SkipReason}");
    // An exception outside a test, such as in a class fixture's Dispose.
    runner.OnErrorMessage = error =>
    {
        Interlocked.Increment(ref errors);
        Print(
            $"Error in {error.MesssageType}",
            $"{error.ExceptionType}: {error.ExceptionMessage}",
            error.ExceptionStackTrace
        );
    };
    runner.OnExecutionComplete = info =>
    {
        result = info;
        completed.Set();
    };

    runner.Start();
    completed.Wait();
    // It can't be disposed before it is idle, which it becomes right after the last callback.
    SpinWait.SpinUntil(() => runner.Status == AssemblyRunnerStatus.Idle);
}

var failed = result!.TestsFailed + errors;
if (result.TotalTests == 0 && errors == 0)
{
    Console.WriteLine(args.Length == 2 ? $"No test matches '{args[1]}'." : "There are no tests.");
    return 0;
}
Console.WriteLine(
    $"{(failed == 0 ? "Passed!" : "Failed!")} Failed: {failed}, "
        + $"Passed: {result.TotalTests - result.TestsFailed - result.TestsSkipped}, "
        + $"Skipped: {result.TestsSkipped}, Total: {result.TotalTests}, on {typeof(object).Assembly.Location}"
);
return failed == 0 ? 0 : 1;

void Print(string title, params string?[] details)
{
    lock (output)
    {
        Console.WriteLine(title);
        foreach (var detail in details)
        {
            if (!string.IsNullOrWhiteSpace(detail))
            {
                Console.WriteLine($"  {detail.TrimEnd().ReplaceLineEndings("\n  ")}");
            }
        }
    }
}
