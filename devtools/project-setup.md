# DevTools: test project setup (as used by RealisticOrbitalTrade)

This is about the in-game `<Mod>.Tests` project. A `<Mod>.UnitTests` project, for tests that run without the game, is set up differently: it uses xunit and builds to its own `bin/<version>`. See `.claude/skills/add-unit-tests/`.

- `Source/<Mod>.Tests/<Mod>.Tests.csproj`: default `OutputPath` (`../../<version>/Assemblies`, from Common.props), so `<Mod>.Tests.dll` sits next to the mod assembly, and:
  ```xml
  <ProjectReference Include="$(ProjectDependenciesBasePath)\Third-Party\DevTools\DevTools\DevTools.csproj"
      AdditionalProperties="RimWorldVersion=$(RimWorldVersion);OutDir=$(MSBuildThisFileDirectory)..\..\$(RimWorldVersion)\Assemblies\">
      <CopyLocal>False</CopyLocal>
      <Private>false</Private>
  </ProjectReference>
  ```
  `AdditionalProperties` passes the version through and overrides DevTools' own `OutDir` (relative to the DevTools clone) so `DevTools.dll` is built into the mod's `<version>/Assemblies`. `ProjectDependenciesBasePath` defaults to `..\..\..` (the `RimWorld/` folder), so DevTools is expected at `RimWorld/Third-Party/DevTools`.
- On 1.7 (net10.0), a project reference compiles against the referenced project's reference assembly unless that project sets `<ProduceReferenceAssembly>false</ProduceReferenceAssembly>`. A mod that ILRepacks its dependencies needs that setting for its tests to see the merged types (DebugAssistance does this). Test code that writes Reflection.Emit assemblies to disk uses `PersistedAssemblyBuilder` on 1.7, since `AssemblyBuilderAccess.Save` is .NET Framework/Mono only (DebugAssistance's `FixtureAssemblyBuilder`).
- No `LoadFolders.xml` entry and no `IfModActive`: the assemblies are in the always-loaded `<version>/Assemblies`, which is gitignored. The `.sln` omits `Release|Any CPU.Build.0` for the test project, so Release/CI builds neither the test assembly nor DevTools, and neither ships. A Release restore of the `.sln` succeeds without a DevTools checkout, so CI needs no DevTools step.
- `<UseTestKit>true</UseTestKit>` compiles `rimworld-utils/TestKit/` (`TestScene`, `SceneFixture`, `StateRestorer`, `LearningHelperPins`, `TestRunKnowledge`, `LogCapture`, and `ScribeRoundTrip` and `DeclaredSettingExtensions` when the project also uses ilyvion.Laboratory) into the test assembly on 1.6 and 1.7, with a global `using ilyvion.TestKit;` and the `Publicize` items it needs. It's compiled from source rather than shipped as a DLL because the game uses the first assembly of a given name it finds in the active mods. A test project that compiles another test project's sources (RealisticOrbitalTrade's integration test projects link `TradeScene.cs`) sets it too. A test project that references another test project through `InternalsVisibleTo` (TacticsMode's `TacticsModeRedux.Achtung.Tests`) doesn't: it gets the kit's types from the referenced assembly, and compiling them a second time causes CS0436.
- Test classes: `[TestFixture(TestType.MainMenu)] internal sealed class X` (`sealed` avoids CA1852). Prefer `.Count` over `.Count()` on lists (CA1829).
- Tests for an integration project (e.g. `<Mod>.SocialEXPFromTrade.Tests`): same reference, but the test assembly keeps its `Integrations/<X>/<version>/Assemblies` output so it loads only when that mod is active; DevTools.dll still lands in `<version>/Assemblies`.
