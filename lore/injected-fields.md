## Declaring an injected field
<!-- hint cs: \bConditionalWeakTable\b|\[InjectedField\b -->

`Waylith.Injection.InjectedFieldAttribute` adds a field to a class you don't own, replacing a hand-rolled `ConditionalWeakTable`. On RimWorld 1.7 the game provides it and adds a real instance field. On 1.6 and earlier, ilyvion's Laboratory 0.29.0 or later provides the same attribute and stores the values in a `ConditionalWeakTable`. The same source works on every version, with no `#if`.

```csharp
using Waylith.Injection;

// An injected field accessor's body never reads its receiver.
#pragma warning disable CA1822 // Mark members as static
internal static class TradeShipExtensions
{
    extension(TradeShip tradeShip)
    {
        [InjectedField]
        public TradeShipData? Data
        {
            get => throw new InvalidOperationException("not injected");
            set => throw new InvalidOperationException("not injected");
        }
    }
}
#pragma warning restore CA1822 // Mark members as static
```

- Declare it in a non-generic `static` class, in an extension block with a named receiver.
- The target must be a non-generic class, not an interface or struct.
- Use getter + setter for a settable field, getter only for one set once by its `Initializer`, or a getter returning `ref T` for by-ref access.
- Accessor bodies must throw as above, never be `extern`: Laboratory rejects accessors without a method body.
- Before 1.7, Laboratory only binds accessors in assemblies that reference Laboratory. Assemblies that only call the accessors need nothing.
- Without `Default` or `Initializer`, the field starts as `default`. `Default` only accepts primitive, enum and string fields.
- Injected fields aren't saved. Scribe the value yourself, e.g. in a postfix on the target's `ExposeData`.

Laboratory's `Source/ilyvion.Laboratory.UnitTests/InjectedFieldShimTests.cs` has a working example of each form, using a test copy of the attribute.

## An `Initializer` runs at different times on 1.7 and on 1.6 and earlier
<!-- hint cs: \[InjectedField\([^\n]*Initializer -->

`Initializer = nameof(Method)` names a static method in the same static class that returns the field's starting value and takes the target instance or nothing.

| Version | When it runs | State of the target |
| --- | --- | --- |
| 1.7 | At the end of the target class's constructor, even if the field is never accessed | Only what that constructor and its base constructors set |
| 1.6 and earlier | On the first access to the field, including a set | Whatever it is by then |

Loading a save constructs the object with its parameterless constructor and fills it in through `ExposeData` afterwards, so on 1.7 the initializer sees null `def`s and default values. Subclass constructor bodies haven't run either.

An initializer must give the same result no matter when, or whether, it runs:

- **Read only what every constructor of the target class sets.** This includes indirect reads, such as formatting the target in a log message: `TradeShip.ToString()` reads `def.label` and throws during loading.
- **Don't read values that change**, such as the target's mutable fields, settings, the current tick or `Rand`.
- **Don't have side effects**, such as registering the target in a list. Before 1.7 it never runs for an object whose field is never accessed.
- **Don't access the field being initialized**, directly or through a constructor it calls. On 1.7 a read gives `default` and a set is overwritten by the returned value; before 1.7 either one recurses endlessly.

Creating an empty collection, or a helper object that only stores a reference to its owner, meets all of these.

For anything else, leave out `Initializer`, make the field nullable and create the value on first use, which behaves the same on every version:

```csharp
public static TradeShipData GetData(this TradeShip tradeShip) =>
    tradeShip.Data ??= CreateData(tradeShip);
```

*Why it's tricky:* an initializer that reads the target's data works on 1.6, and on 1.7 for newly created objects. It only fails on 1.7 when a save is loaded, and if the read is in a dev mode log message, only with dev mode on. Test it with a save/load round trip on 1.7.
