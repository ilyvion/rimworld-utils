# DevTools: test plans (tests that need another mod)

A test that needs another mod loaded goes in the normal test project, with the fixture gated on that mod, and runs through a test plan that loads it. Examples: RealisticOrbitalTrade's `TestPlans/*.xml`, NeuralSuperchargerOwnership's `TestPlans/BiotechForGravship.xml` with `Source/NeuralSuperchargerOwnership.Tests/BiotechForGravshipTests.cs`.

1. **Gate the fixture** with `[LoadIfModsActive("<other packageId>")]` (or a DLC gate). In the normal run the mod isn't active, so the fixture isn't registered and doesn't fail. If the test needs the other mod's types, either put it in a test project for that integration (see `project-setup.md`, last bullet) or reach them through defs (`DefDatabase<ThingDef>.GetNamed(...)`, a `ThinkTreeDef`'s nodes found by `GetType().FullName`) instead of referencing the other mod's assembly.
2. **Write the plan** as `TestPlans/<Name>.xml` at the mod root. DevTools reads every `*.xml` under that folder, at any depth, with `DirectXmlLoader`:
   ```xml
   <TestPlan>
       <name>BiotechForGravship</name>
       <jobs>
           <li>
               <name>Biotech for Gravship</name>
               <commandLineArgs>--test</commandLineArgs>
               <loadWithMods>
                   <li>brrainz.harmony</li>
                   <li>ludeon.rimworld</li>
                   <li>ludeon.rimworld.ideology</li>
                   <li>ludeon.rimworld.biotech</li>
                   <li>ludeon.rimworld.odyssey</li>
                   <li>als.biotechgravship</li>
                   <li>ilyvion.neuralsuperchargerownership</li>
               </loadWithMods>
               <timeOut>900</timeOut>
           </li>
       </jobs>
   </TestPlan>
   ```
   - `name` is what `--test-plan` (`run_tests.sh --plan`) matches, case-insensitively. A plan with no `jobs` is skipped with a warning.
   - Each job runs as one child game process, one job after another. A job's `name` is the fixture name in `Test.log`.
   - `commandLineArgs` is appended to the child's command line after `--pid <host> -e`. It must include `--test`, since the child doesn't get it otherwise, and may add `--where "<filter>"`. Plain `--test` runs the whole suite with the other mod loaded, gated fixtures included.
   - `loadWithMods` is the child's whole mod list, written to `ModsConfig.xml` in the order given. Include every dependency (Harmony, Core, needed DLCs, the other mod's own dependencies from its `About.xml`) and the host mod itself, or the job fails with `Loading mod list without plan runner ... loaded`. The list is lowercase package ids, as in `ModsConfig.xml`. The parent puts its own list back after the plan.
   - `timeOut` is in **seconds** (`TestProcess.WaitForProcess` compares it with `Time.realtimeSinceStartup`). The child is killed and the job fails once it runs longer. If it's left out or not positive, `DefaultTimeOut` (`600`, 10 minutes) applies. The time includes the child's game startup, so set it for a job that can take longer.
3. **Ship it to the dev build only.** Add `"TestPlans"` to `EXTRA_FILES` in `.vscode/build_config.sh` so the dev build installs it, and leave it out of the workflows' `extra_files`, so it doesn't ship.
4. **Run it** with `scripts/run_tests.sh --plan <Name> [<version>]`, which waits for `Test plan finished. Result:` rather than `Test runner finished. Result:` (see "Test plans in agent sessions" below). The child's game log is `.savedatafolder/<version>/Player-child<N>.log`.

## Test plans in agent sessions

- **`--test-plan` in agent sessions (`run_tests.sh --plan`): use it only when a test needs a different mod list or process, otherwise run the unit tests.** A plan job (`Testing/Plan/TestProcess.cs`, `TestPlanManager.cs`) starts a second game process and can rewrite the mod list. Verified in a live run with `--test-plan <name> --exit`: the parent spawned the child, the child passed, both exited, and `ModsConfig.xml` was restored.
    - *Launcher requirements.* DevTools only acts when `--pid <packageId>` is present; `gabs-launch.sh` injects it for `--test`/`-t`, `--test-plan`/`-p` and `--smoke-test`/`-s`, and writes the matching `Configs/<Unit|TestPlan|SmokeTest>Config.xml`. The plan XML lives in `<mod>/TestPlans/*.xml`; the project's `build_config.sh` must list `TestPlans` in `EXTRA_FILES` so the dev build copies it into the installed mod.
    - *ModsConfig.xml is rewritten and restored only on a clean finish.* If the job sets `loadWithMods`, the parent calls `ModsConfig.SaveFromList(...)` on the live config before spawning and restores the original list in `OnTestRunnerEnd`. If the game is stopped or killed mid-plan (`run_tests.sh --stop`, a crash) the instance keeps the plan's mod list. `gabs-launch.sh` keeps timestamped backups (`.savedatafolder/<version>/Config/ModsConfig.xml.bak-*`, newest 5, written when the content changed) at the start of every test launch; restore by copying the wanted one over `ModsConfig.xml`.
    - *Child launch arguments.* The child is started with `--pid <host> -e --child-index <N>`, the parent's `-savedatafolder`, a `-logfile` named `<parent log name>-child<N><ext>` (e.g. `Player-child0.log`, `Player-child1.log`, ...), and the parent's `-NoWindow` and `-NoFileLog` (each only when the parent has it), then the job's `commandLineArgs` (filter with `--where`), then `-ColdBoot` (the parent holds locks on the texture cache files); arguments the job sets itself are not overridden. When the child gets no `-logfile` (on 1.7, which has no `-logfile` option, so `gabs-launch.sh` starts the parent with `-NoFileLog` instead), the parent redirects the child's stdout and stderr, with terminal color codes removed, to `Player-child<N>.log` in the DevTools log folder (`<log><folder>` of `TestPlanConfig.xml`, i.e. `.savedatafolder/<version>/` with `gabs-launch.sh`, next to `Test.log`), so the child's output stays out of the parent's `Player.log`. The executable is `Environment.ProcessPath` (on 1.6, the current process's main module). `N` is the job's zero-based index within `TestPlan.jobs` (`TestPlanJob.childIndex`, assigned by `TestPlanManager`), so each child of a multi-job plan has its own `Player-child<N>.log`. It inherits the environment and Flatpak sandbox (including `HARMONY_LOG_FILE` and the `GABP_*` variables). `DEVTOOLS_TEST_CHILD=1` is added to its environment.
    - *Two game instances at once.* The child is a full second RimWorld process, doubling memory and load time; on 1.7 it has no window (inherited `-NoWindow`), on 1.6 it opens a minimized window. A 1.7 `--pid --test --exit -NoWindow` run with the "run in background" preference off stalled at the main menu without starting the tests, so `gabs-launch.sh` switches `runInBackground` on in `Prefs.xml` for launches without GABS (under GABS, RimBridgeServer turns it on). The parent polls until the child exits and kills it after `timeOut` seconds (see `timeOut` above for the default), reporting a failure. The child's own game log is `Player-child<N>.log` (see above).
    - *`Test.log` is shared and combined by design, not clobbered.* Parent and every child write to the same `Test.log` in the same folder, but this is safe: `TestRunner.TestRoutine` opens the plan's `DevLog.Enabler`/`Logger` **once, before the `foreach` loop that runs the plan's jobs**, and keeps it open (as the mutex owner, `FileMode.Create`) until every job has finished. Each child has `DEVTOOLS_TEST_CHILD=1` in its environment, which makes its `Logger` decline ownership and use `FileMode.Append`, and every write first seeks to the end of the file (`Logger.cs`/`TextLogWriter.cs`), so no process truncates or overwrites another's lines mid-plan. Since jobs run one at a time, the end result is every job's results appended in order into one combined `Test.log` for the whole plan, which is the desired behavior (one file/list for the whole plan's outcome) rather than a bug.
    - *Waiting on plan completion: use `"Test plan finished. Result:"`, not `"Test runner finished. Result:"`.* `TestPlanManager.OnTestRunnerEnd` writes its own distinct `Test plan finished. Result: Passed|Failed` line for the plan's overall result, precisely because a job can itself run a nested unit-test suite (`--test --exit` in its `commandLineArgs`) whose child process writes its own ordinary `Test runner finished. Result:` line into the same shared `Test.log` partway through the plan. A wait loop written for a single `--test` run (`grep -q "Test runner finished. Result:"`) would match on that first child's line instead of the plan actually finishing; for a plan, wait for `Test plan finished. Result:` instead (`scripts/wait_for_test_runner.sh --plan`), which is written once, by the parent, only after every job has completed.
