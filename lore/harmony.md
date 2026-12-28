## Depend on the Harmony mod; never ship `0Harmony.dll`
<!-- hint csproj: Lib\.Harmony -->

**Do:** compile against the `Lib.Harmony` NuGet package, which `Common.props` references with `ExcludeAssets=runtime` in the version that fits each RimWorld version, and depend on Brrainz's mod in `About.xml`:

```xml
<modDependencies>
  <li>
    <packageId>brrainz.harmony</packageId>
    <displayName>Harmony</displayName>
    <steamWorkshopUrl>steam://url/CommunityFilePage/2009463077</steamWorkshopUrl>
    <downloadUrl>https://github.com/pardeike/HarmonyRimWorld/releases/latest</downloadUrl>
  </li>
</modDependencies>
<loadAfter>
  <li>brrainz.harmony</li>
</loadAfter>
```

**Why:** that mod loads one `0Harmony.dll` before any other mod runs. If two mods ship different builds of it, only one is loaded, and the other mod's patches fail at startup: with a `TypeLoadException` on Mono, and on 1.7 because the second DLL doesn't load (see `runtime-17.md`, "On 1.7, two mods can't load different builds of a DLL with the same name").

## Change specific call sites with a transpiler
<!-- hint cs: \[HarmonyPrefix\]\s*(\w+ )*static bool\b|\bstatic bool Prefix\( -->

**Do:** to change part of what a method does, such as leaving out a few buttons in `Bill.DoInterface`, decompile it, find the calls to change, and redirect each to a wrapper with the same signature (static, same parameter types in order, same return type). The wrapper makes the original call or skips it, depending on state such as a flag that a prefix without a return value sets.

```csharp
[HarmonyPatch(typeof(Bill), nameof(Bill.DoInterface))]
static class Bill_DoInterface_Patch
{
    static bool HideButtons; // set by a prefix that doesn't skip the original

    static readonly MethodInfo? ButtonImage = AccessTools.Method(
        typeof(Widgets), nameof(Widgets.ButtonImage),
        [typeof(Rect), typeof(Texture2D), typeof(bool), typeof(string)]);

    static readonly MethodInfo Replacement =
        ((Func<Rect, Texture2D, bool, string?, bool>)ButtonImageIfShown).Method;

    static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
    {
        var replaced = false;
        foreach (var instruction in instructions)
        {
            if (ButtonImage != null && instruction.Calls(ButtonImage))
            {
                instruction.operand = Replacement;
                replaced = true;
            }
            yield return instruction;
        }
        if (!replaced)
            Log.Error("[MyMod] Bill.DoInterface has no call to Widgets.ButtonImage to replace.");
    }

    static bool ButtonImageIfShown(Rect butRect, Texture2D tex, bool doMouseoverSound, string? tooltip) =>
        !HideButtons && Widgets.ButtonImage(butRect, tex, doMouseoverSound, tooltip);
}
```

Check the overload against the decompiled call.

**Why:** the rest of the original runs as before, and so do other mods' transpilers on it, which a prefix that replaces the method turns off.

## For logic that runs every tick on a map, use a `MapComponent`, not a `GameCondition` or a Harmony patch
<!-- hint cs: :\s*GameCondition\b -->

**Do:** subclass `MapComponent` and override `MapComponentTick()`. RimWorld finds the class by itself, without XML, a DefOf or a patch. That also fits logic that is always on while a setting is.

## In a patch on a `Thing` method, cast to `ThingWithComps` to get a comp
<!-- hint cs: [(,]\s*(ref )?Thing __instance\b -->

**Symptom:** CS1061: `'Thing' does not contain a definition for 'GetComp'`.

**Do:**

```csharp
if (__instance is not ThingWithComps thing)
    yield break;
var forbiddable = thing.TryGetComp<CompForbiddable>();
if (forbiddable == null)
    yield break;
```

**Why:** comps are on `ThingWithComps`, and `__instance` has the type that the patch names.

## Compare a rect with the mouse through `Event.current.mousePosition`, not `Input.mousePosition`
<!-- hint cs: \bInput\.mousePosition\b -->

**Symptom:** the distance between the mouse and a button is wrong when the UI scale isn't 1.

**Do:** in a patch on a method that runs during `OnGUI`, use `Event.current.mousePosition`, which is in the same space as the method's `Rect` parameters. To use the distance in `Update`:

1. Compute it in the patch, during OnGUI, and store the smallest in a static field.
2. Reset the field once per frame, in a prefix on `UIRoot.UIRootOnGUI` that compares `Time.frameCount`.
3. Read it from `GameComponentUpdate()`, one frame later.

**Why:** `Event.current.mousePosition` takes `GUI.matrix`, the UI scale and scroll views into account. `Screen.height - Input.mousePosition.y` is in screen pixels, which differ from GUI units unless `Prefs.UIScale` is 1.

## When patching an overloaded method, list every parameter type, optional ones included
<!-- hint cs: \bMakeByRefType\b|\bArgumentType\.|\bTargetMethod\(\) -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** at startup, one of these, often inside a `TypeInitializationException` or `TargetInvocationException` that doesn't name the patch; the original method is named near the bottom of the stack trace:

```
HarmonyException: Ambiguous match for HarmonyMethod[(class=Verse.Widgets, methodname=ButtonText, type=Normal, args=undefined)]
```

```
HarmonyLib.HarmonyException: Patching exception in method null
---> System.ArgumentException: Undefined target method for patch method static System.Void MyMod::Patch_X(...)
```

**Do:** get the signature from the decompiler MCP (`list_members`, `get_member_signature`), and list all of its types:

```csharp
[HarmonyPatch(typeof(Widgets), nameof(Widgets.ButtonText),
    [typeof(Rect), typeof(string), typeof(bool), typeof(bool), typeof(Color), typeof(bool), typeof(TextAnchor?)])]
```

```csharp
[HarmonyPatch(typeof(LetterStack), nameof(LetterStack.ReceiveLetter),
    [typeof(Letter), typeof(string), typeof(int), typeof(bool)])]
```

`IncidentQueue.Add(QueuedIncident)` and `Add(IncidentDef, int, IncidentParms, int)` are another such pair. After fixing one, expect the next: the first patch that fails stops `PatchAll`, so later mistakes haven't shown yet.

**Why:** the array has to equal the parameter list exactly. `ReceiveLetter(Letter let, string debugInfo = null, int delayTicks = 0, bool playSound = true)` has four parameters, whatever a call leaves out, so `[typeof(Letter), typeof(string)]` matches nothing.

## To patch a method with `out` or `ref` parameters, pass `ArgumentType`s or use `TargetMethod`
<!-- hint cs: \bMakeByRefType\b|\bArgumentType\.|\bTargetMethod\(\) -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Undefined target method for patch method ...`, although the parameter types look right, or CS0182 for `typeof(string).MakeByRefType()` in the attribute.

**Do:** give one `ArgumentType` for each parameter (`Out` or `Ref` for these):

```csharp
[HarmonyPatch(typeof(InteractionWorker_RecruitAttempt), nameof(InteractionWorker_RecruitAttempt.DoRecruit),
    [typeof(Pawn), typeof(Pawn), typeof(string), typeof(string), typeof(bool), typeof(bool)],
    [ArgumentType.Normal, ArgumentType.Normal, ArgumentType.Out, ArgumentType.Out, ArgumentType.Normal, ArgumentType.Normal])]
```

or look the method up at runtime, with `MakeByRefType()` for both `out` and `ref`:

```csharp
[HarmonyPatch]
public static class Patch_RecruitSucceed
{
    static MethodBase? TargetMethod() =>
        AccessTools.Method(
            typeof(InteractionWorker_RecruitAttempt),
            nameof(InteractionWorker_RecruitAttempt.DoRecruit),
            [
                typeof(Pawn), typeof(Pawn),
                typeof(string).MakeByRefType(), typeof(string).MakeByRefType(),
                typeof(bool), typeof(bool),
            ]);

    public static void Postfix(Pawn recruiter, Pawn recruitee) { ... }
}
```

**Why:** `typeof(string)` isn't the type of an `out string` or `ref string` parameter, and `MakeByRefType()` isn't a constant, which an attribute needs.

## To record rects of a method that calls itself, use a prefix: postfixes run in reverse order

**Symptom:** code that walks back through the recorded rects to find a row's parent finds a sibling, although each rect is right.

**Do:** record the position, such as `curY`, in a prefix. Use a postfix only for what is known after the children, such as the final `curY`.

**Why:** in a method like `Listing_TreeThingFilter.DoCategory`, which reaches itself through `DoCategoryChildren`, the postfix of the outer call runs after those of the inner ones, so children come before their parent.

## `GameComponentUpdate` doesn't run in the main menu or during game setup: patch `UIRoot_Entry.UIRootUpdate`
<!-- hint cs: \bUIRoot_Entry\b|override void GameComponentUpdate\b -->

**Symptom:** input handling in a `GameComponent` does nothing in the main menu or on the pages for scenario, storyteller, world parameters (`Page_CreateWorldParams`) and starting pawns (`Page_ConfigureStartingPawns`).

**Do:** handle input there from a postfix on `UIRoot_Entry.UIRootUpdate`, which runs once per frame in `ProgramState.Entry`. `UIRoot_Play.UIRootUpdate` is its counterpart in a game.

**Why:** the game calls `GameComponentUpdate` only when there is a `Current.Game` that is being played, so removing a check of `Current.ProgramState` from it changes nothing.

## Harmony version mismatch between your build and the runtime kills every def in the mod

**Symptom:** `Type X is not a Def type or could not be found` for every def of the mod, and one `ReflectionTypeLoadException getting types in assembly X`, which names the cause:

```bash
rg -B2 -A30 "ReflectionTypeLoadException getting types" .savedatafolder/<version>/Player.log
```

**Do:** compile against a version that the Harmony mod's `0Harmony.dll` satisfies. `Common.props` sets it. `scripts/check_harmony.sh` lists the Harmony API that the built mod uses and the installed Harmony mod lacks.

**Why:** on 1.6 and earlier, Mono doesn't bind a type such as `HarmonyLib.CodeInstruction`, compiled against one version of `0Harmony`, to another version, even though the assemblies have no strong name. On 1.7, CoreCLR accepts the same or a higher version and refuses a lower one (tested on .NET 10 outside the game). `Assembly.GetTypes()` then throws, and the game uses no type of the assembly.

## To patch every override of a method, enumerate the subclasses and patch those that declare it
<!-- hint cs: \bTargetMethods\(\) -->

**Symptom:** a patch on an abstract or virtual method, such as `PawnColumnWorker.DoCell`, never runs for its overrides.

**Do:** at startup, patch each subclass that has an override, those of DLCs and other mods included:

```csharp
[StaticConstructorOnStartup]
static class PawnColumnWorkerPatcher
{
    static PawnColumnWorkerPatcher()
    {
        var harmony = new Harmony("yourmod.PawnColumnWorkers");
        var postfix = new HarmonyMethod(((Action<Rect, Pawn>)DoCellPostfix).Method);
        foreach (var type in typeof(PawnColumnWorker).AllSubclassesNonAbstract())
        {
            var method = AccessTools.Method(type, nameof(PawnColumnWorker.DoCell),
                [typeof(Rect), typeof(Pawn), typeof(PawnTable)]);
            // The type that declares an inherited method gets the patch.
            if (method == null || method.DeclaringType != type)
                continue;
            try
            {
                harmony.Patch(method, postfix: postfix);
            }
            catch (Exception ex)
            {
                Log.Warning($"[MyMod] Could not patch {type.FullName}: {ex}");
            }
        }
    }

    static void DoCellPostfix(Rect rect, Pawn pawn) { ... }
}
```

- `[StaticConstructorOnStartup]` runs after all mods' assemblies are loaded, so `AllSubclassesNonAbstract` finds every subclass.
- Use a Harmony ID of its own for these patches.
- Keep the check of `DeclaringType`. `AccessTools.Method` also returns an inherited method, and patching it through the subclass throws `You can only patch implemented methods/constructors`.
- Catch exceptions for each type, so that one unusual subclass doesn't stop the rest.
- If the postfix only observes, catch exceptions in it too and log them once (`Log.ErrorOnce`), so that it can't break the drawing of cells.

**Why:** a virtual call goes straight to the override. An abstract method has no body to patch.

## Don't patch a generic method or a method of a generic class if `T` is a reference type
<!-- hint cs: \bMakeGenericMethod\b|\[HarmonyPatch\(typeof\(\w+< -->

**Symptom:** thousands of `InvalidCastException: Specified cast is not valid` or `ArrayTypeMismatchException: Attempted to access an element as a type incompatible with the array` in `Exception filling window for X`, often shortened to a `[Ref XXXX]` line. `X` uses another `T` than the one you patched, and nothing fails at startup.

**Do:** patch a non-generic method that the generic one calls, and limit it with a nesting counter and a check that the window is open. For `TabDrawer.DrawTabs<T>`, patch `TabRecord.Draw` or `Widgets.ButtonInvisible`. For `Dialog_ManagePolicies<T>.DoPolicyListing`, patch `Widgets.BeginScrollView` and `Widgets.EndScrollView`, limited by `IsOpen` and the width, to get the outer rect. If there is no such method, do without the patch.

That covers `Widgets.HorizontalSlider<T>`, `Widgets.TextFieldNumeric<T>`, `Window<T>.DoWindowContents` and any other. `Widgets.TextFieldNumeric` with `int`, `float` or `long` happens to work, because callers use only those types.

**Why:** on Mono and CoreCLR alike, all instantiations over reference types share one compiled body. A patch on `MakeGenericMethod(typeof(TabRecord))` also runs for `DrawTabs<ResearchTabRecord>`, where its cast of the parameter to `List<TabRecord>` fails. In the same way, patches on `Dialog_ManagePolicies<DrugPolicy>.DoPolicyListing` and its variants for food and reading policies break the one for `ApparelPolicy`.

An open generic method can't be patched at all: Harmony 2 (1.6 and earlier) fails with `Patch target not found`, and Harmony 3 (1.7) throws `NotSupportedException: Specified method is not supported.`

## Before 1.7, a patch has no effect on callers compiled before it was applied, if they inlined the method

**Symptom:** a patch on a small non-virtual method is applied without an error, but has no effect for some callers, depending on what ran first.

**Do:**

- Apply the patch before any caller runs for the first time.
- For a patch that has to be applied later, call `harmony.Patch(method)` without any patches before the callers first run. That keeps the method from being inlined.
- To repair a caller that was already compiled, call `harmony.Patch(caller)` without any patches, after patching the method. Before that, it has no effect. A method that inlined the caller has to be patched itself.
- In a test that patches a method and calls it, apply the patch in setup code, not in the test method, which is already compiled when it applies the patch.
- Otherwise patch a larger or virtual method that calls the small one.

On 1.7, the game needs none of this.

**Why:** the JIT copies small non-virtual methods into their callers. On Mono (1.6 and earlier), which compiles a method on its first call, Harmony replaces the method, not those copies. On 1.7, the game's modified .NET runtime makes such callers use the patch. Standard .NET, which runs the unit tests for 1.7, doesn't, once a caller is optimized.

Laboratory's `InlinedCallersTests` check this: in the game on 1.6 and 1.7, and outside it for every version.

## Before 1.7, `UnpatchAll(id)` also removes other Harmony ids' patches that use the same patch methods
<!-- hint cs: \bUnpatchAll\( -->

**Symptom:** if one assembly's patches are applied under two ids, `UnpatchAll` with either id removes both.

**Do:** to remove only one id's patches on every version, use the overload of `Unpatch` that takes an id:

```csharp
foreach (var original in harmony.GetPatchedMethods().ToList())
{
    harmony.Unpatch(original, HarmonyPatchType.All, harmony.Id);
}
```

`Unpatch(original, patchMethod)` ignores the owner on every version, 1.7 included.

**Why:** the Harmony versions for 1.6 and earlier find the patches to remove by their owner, but then remove them by patch method, whoever owns them.

## Keep `typeof` of an optional mod's types out of the main assembly's patches
<!-- hint cs: \bHasActiveModWithName\b -->

**Symptom:** `System.TypeLoadException: Could not resolve type with token 010000xx` when the optional mod isn't active, which stops the whole mod.

**Do:** give the integration its own assembly, loaded only with the other mod. Its code uses the other mod's types directly, with `[HarmonyPatch(typeof(X))]` and `Publicize`. `RealisticOrbitalTrade` has a working setup (`Source/RealisticOrbitalTrade.DynamicTradeInterface/` and its `LoadFolders.xml`):

- A `.csproj` for each integration, with `AssemblyName` set to the integration's name and `OutputPath` to `../../Integrations/<Name>/$(RimWorldVersion)/Assemblies`.
- A `ProjectReference` to the main project and a `Reference` to the other mod's DLL, both with `CopyLocal` False and `Private` false, so that neither is copied to the output.
- `Integrations/<Name>/<version>` in `LoadFolders.xml` for each game version, with `IfModActive="<other mod's packageId>"`.

For a single method, patch it by hand from the main assembly, with `object` in place of the other mod's types:

```csharp
public static void PatchOptionalMod(Harmony harmony)
{
    if (!ModsConfig.IsActive("author.optionalmod"))
        return;
    var method = AccessTools.Method(AccessTools.TypeByName("OptionalMod.SomeClass"), "SomeMethod");
    if (method == null)
    {
        Log.Error("[MyMod] OptionalMod.SomeClass.SomeMethod was not found.");
        return;
    }
    harmony.Patch(method, postfix: new HarmonyMethod(((Action<object>)Postfix).Method));
}

static void Postfix(object __instance) { ... }
```

**Why:** `PatchAll` reads the attributes of every type in the assembly, and reading `[HarmonyPatch(typeof(X))]` makes the runtime resolve `X`, before any check that you write. A type in a method signature does the same.

## Before 1.7, one lambda that uses a missing type breaks the other lambdas of its class

**Symptom:** a method that never mentions the missing type throws:

```
BadImageFormatException: Could not resolve field token 0x040001cc, due to: Could not load type of field 'MyClass+<>c:<>9__11_0' (1) due to: Could not load file or assembly '...'
```

**Do:** put a lambda whose delegate type uses an optional mod's type (`Func<OptionalType, bool>`) in a class of its own, or write it as a loop or a named method.

**Why:** the compiler caches a class's non-capturing lambdas in static fields of one nested class (`<>c`), typed by their delegates. Mono resolves the types of all those fields when it first uses the class. CoreCLR (1.7) resolves only what it uses.

**Unverified:** seen with Mono 6.12 outside the game, where `Assembly-CSharp` was the missing assembly; the game's own fork of Mono wasn't tested.

## Filter what a vanilla method iterates over with a `ref IEnumerable<T>` parameter in a prefix
<!-- hint cs: \bref IEnumerable<[^\n]+> (?!__result)\w -->
<!-- checked: 1.6, 1.7 -->

**Do:** declare the parameter as `ref` in the prefix, although the original doesn't, and assign the filtered sequence to it:

```csharp
[HarmonyPatch(typeof(GizmoGridDrawer), nameof(GizmoGridDrawer.DrawGizmoGrid))]
static class Patch_FilterArchitectGizmos
{
    static void Prefix(ref IEnumerable<Gizmo> gizmos)
    {
        if (ShouldFilter())
            gizmos = gizmos.Where(ShouldKeep);
    }
}
```

**Why:** Harmony passes the original's argument by reference, and the whole original body runs after the prefix with the new value, also if it first copies the sequence to a list, as `DrawGizmoGrid` does. No part of the original has to be written again.

## A patch's parameters must have the same names as the original's

**Symptom:** `System.Exception: Parameter "rect" not found in method static System.Boolean Verse.Widgets::ButtonInvisible(...)` during `PatchAll`, which leaves the patches after it unapplied. The compiler reports nothing.

**Do:** copy the names from the decompiled method. The rect has a different name in different `Widgets` methods:

| Method | Parameters |
| --- | --- |
| `ButtonInvisible` | `Rect butRect, ...` |
| `ButtonImage` | `Rect butRect, Texture2D tex, ...` |
| `BeginScrollView` | `Rect outRect, ref Vector2 scrollPosition, Rect viewRect, ...` |
| `ButtonText` | `Rect rect, ...` |

**Why:** Harmony matches the parameters by name, not by position.

## `Widgets.RadioButton` has no overload with a `Rect`: patch `ButtonInvisible`
<!-- hint cs,search: \bRadioButton\b -->

**Symptom:** `Undefined target method for patch method ...` for a patch on `RadioButton` with `[typeof(Rect), typeof(bool), typeof(bool)]`.

**Do:** to catch clicks on radio buttons, patch `Widgets.ButtonInvisible`.

**Why:** the overloads are `(Vector2, bool, bool)` and `(float, float, bool, bool)`. Both call `Widgets.ButtonInvisible(butRect)` with the 24×24 rect of the indicator, and `RadioButtonLabeled(Rect, ...)` calls `ButtonInvisible(rect)`.

## Publicize a private method that you patch, so that `nameof` works
<!-- hint cs: \[HarmonyPatch\([^)\n]*\),\s*" -->

**Symptom:** `CS0117: 'Pawn_HealthTracker' does not contain a definition for 'MakeDowned'`.

**Do:** add `<Publicize Include="Assembly-CSharp:Verse.Pawn_HealthTracker.MakeDowned" />` to the `.csproj`, and use `[HarmonyPatch(typeof(Pawn_HealthTracker), nameof(Pawn_HealthTracker.MakeDowned))]`.

**Why:** `nameof` needs access to the member. Harmony doesn't, so a string would also work, but nothing would report a renamed method until the game starts.

## Patch an inherited method on the type that declares it
<!-- hint cs: \[HarmonyPatch\([^\n]*\.(GetInspectString|GetGizmos|GetFloatMenuOptions|ExposeData|SpawnSetup|DeSpawn|Destroy|Tick\w*|DrawAt|Print|CompTick\w*)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Undefined target method for patch method ... ::Postfix` from `PatchAll`, and the patches that weren't applied yet are lost. From a static constructor, it is a `TypeInitializationException`. Patching by hand throws `You can only patch implemented methods/constructors. Patch the declared method ... instead.`

**Do:** patch the type that declares the method, take that type as `__instance`, and return early unless `__instance is YourTargetType`. For example, `MainTabWindow_Work` overrides neither `RequestedTabSize` (patch `MainTabWindow_PawnTable`) nor `PreOpen`, while `MainTabWindow_Architect` overrides both.

**Why:** `nameof(Derived.SomeMethod)` compiles for an inherited method, but Harmony needs one that the type itself declares or overrides.

## In a patch on a method that is called often, check the setting and the common cases first
<!-- hint cs: \[HarmonyPatch\([^\n]*(Tick|OnGUI|DoWindowContents) -->

**Symptom:** the game stutters without an error.

**Do:**

1. Start with the cheapest check: `if (!settings.featureEnabled) return;`.
2. Then leave for the bulk of the calls: `if (victim is not Pawn pawn || !pawn.IsColonistPlayerControlled) return;`.
3. Patch `Hediff.Tick`, `Pawn.Tick` or `ThingWithComps.Tick` only if you measured the cost. Look for an event first: `Pawn_HealthTracker.NotifyPlayerOfKilled` runs once per death.

**Why:** the cost is in the number of calls. `Hediff.Tick` runs for each hediff of each pawn on each tick, easily over 5000 times a second in the middle of a game, so an allocation or a reflection call adds up. `DamageWorker.Apply` is another such method.

## To limit where AI pawns go, patch `Reachability.CanReach`, not the code that picks jobs or targets
<!-- hint cs,search: \bReachability\.CanReach\b|\bBestAttackTarget\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** pawns that a patch on one AI class keeps out of an area still go there for another reason.

**Do:** return `false` as the result for forbidden destinations (for example, everything that isn't roofed). Most AI code then drops them from its candidates:

```csharp
// <Publicize Include="Assembly-CSharp:Verse.Reachability.map" />
[HarmonyPatch(typeof(Reachability), nameof(Reachability.CanReach),
    [typeof(IntVec3), typeof(LocalTargetInfo), typeof(PathEndMode), typeof(TraverseParms)])]
static class Patch_KeepOutOfForbiddenZones
{
    static bool Prefix(Reachability __instance, LocalTargetInfo dest, TraverseParms traverseParams, ref bool __result)
    {
        var pawn = traverseParams.pawn;
        if (!ShouldConstrain || pawn == null || pawn.IsColonist)
            return true;
        if (__instance.map is not { } map || !IsForbiddenZone(map, dest.Cell))
            return true;
        __result = false;
        return false;
    }
}
```

These don't ask it, or ask it without a pawn:

- `GenClosest.ClosestThingReachable` searches region by region first, and calls `CanReach` only in its global fallback search. Filter its results through its `validator`.
- A ranged pawn can shoot a target from where it stands without checking whether it can reach it.
- `Pawn_PathFollower.StartPath` passes `TraverseParms` without a pawn, so the sample lets those calls through.

Don't deny paths in `StartPath` or jobs in `Pawn_JobTracker.StartJob` instead. By then the AI has chosen the target, and tends to choose it again. When vanilla's `StartPath` can't reach the destination, it calls `PatherFailed`, which ends the job, unless the job is stale.

If a job of your own keeps the pawn in place, such as one that waits in a shelter, end it once the pawn is where it may be, or call `pawn.jobs.CheckForJobOverride()` now and then, which a job with an `expiryInterval` and `checkOverrideOnExpire` does when it expires. Without that, the pawn won't start to fight: during a job, `Pawn_JobTracker.JobTrackerTickInterval` runs only the constant think tree, and `JobGiver_AIFightEnemy` is in the main one.

**Why:** dozens of AI classes choose targets on their own: `JobGiver_AIFightEnemy`, `TrashUtility.ShouldTrashBuilding`, `JobGiver_AIGotoNearestHostile`, `JobGiver_AISapper`, `JobGiver_AIDefendPoint`, lords' duties, breaching, infestations, escorts, hunting. A patch on `AttackTargetFinder.BestAttackTarget` covers only combat. What most of them share is the reachability check, usually through `pawn.CanReach`: `BestAttackTarget` with its reachability flags, `TrashUtility`, `CastPositionFinder`, `JobGiver_AISapper`, `JobGiver_AIGotoNearestHostile` and others.

**Unverified:** what happens to pawns in the game when a patch denies paths in `StartPath` or jobs in `StartJob`.

## On 1.6, patch ideology styles through `IdeoStyleTracker.StyleForThingDef`
<!-- hint cs,search: \b(Pawn_StyleTracker|IdeoStyleTracker|StyleForThingDef|StyleCategoryPair)\b -->

**Symptom:** code for 1.5 throws `HarmonyException: Patching exception in method null` from `PatchAll`, because a member no longer exists.

**Do:** use a postfix on `StyleCategoryPair StyleForThingDef(ThingDef thing, Precept precept)`, for items of a pawn (hair, beard, tattoos) and for the styles of things. `__result` can be null.

- `Pawn_StyleTracker.StyleCategory` doesn't exist on 1.6.
- `StyleCategoryPair` is a class with the public fields `StyleCategoryDef category` and `ThingStyleDef styleDef`.
- `CompStyleable` has a property `StyleCategoryDef`, not `StyleDef`. Its backing field is `styleDef`.
- `Faction.ideos` is a field of type `FactionIdeosTracker`.
- `Ideo.style` is a field of type `IdeoStyleTracker`, not a `StyleCategoryDef`.

## In a postfix that changes `ref __result`, handle null
<!-- hint cs: \bref [\w<>.]+\? __result\b -->

**Do:** if the method returns a reference type, create the object before setting its fields: `__result ??= new StyleCategoryPair();`.

**Why:** lookups often return null in normal cases. `IdeoStyleTracker.StyleForThingDef` does for every ThingDef that the ideoligion has no style for, which is common when pawns are generated.

## From 1.5, hide a pawn by patching `Pawn.DynamicDrawPhaseAt`, not `DrawAt`
<!-- hint cs: \[HarmonyPatch\([^\n]*\bDrawAt\b|\bDynamicDrawPhaseAt\b -->

**Symptom:** a prefix on `Pawn.DrawAt` that returns `false` is applied without an error, but the pawn is still drawn.

**Do:**

```csharp
[HarmonyPatch(typeof(Pawn), nameof(Pawn.DynamicDrawPhaseAt))]
public static class Patch_HidePawn
{
    public static bool Prefix(Pawn __instance) => !ShouldHide(__instance);
}
```

**Why:** pawns are drawn through `DynamicDrawPhaseAt(DrawPhase, Vector3, bool)`, in the phases PreDraw, ParallelPreDraw and Draw. To follow it further, look at `RenderPawnInternal` and `ParallelPreRenderPawnAt` in `PawnRenderer`.

## From 1.5, `OutcomeChance` is `RitualOutcomePossibility` and `ExpectedOutcomeDesc` is `QualityFactor`
<!-- hint cs,search: \b(OutcomeChance|ExpectedOutcomeDesc)\b -->

**Symptom:** CS0115 (no suitable method found to override) in ritual code from 1.4. Harmony patches that find `ApplyExtraOutcome` by name still work.

**Do:** rename them. The logic is the same:

- `RitualOutcomeEffectWorker_FromQuality.ApplyExtraOutcome(..., OutcomeChance outcome, ...)` → `..., RitualOutcomePossibility outcome, ...`
- `RitualOutcomeComp_Quality.GetExpectedOutcomeDesc(...)`, which returned `ExpectedOutcomeDesc` → `RitualOutcomeComp.GetQualityFactor(...)`, which returns `QualityFactor`. Its field `effect` is now `qualityChange`; `label`, `count`, `quality`, `positive` and `priority` are as before.
