// globalusings.cs
// Copyright (c) 2025–2026 Alexander Krivács Schrøder

// Every mod compiles this file. Keep it read-only (chmod a-w): an IDE's "remove unnecessary usings" fix would
// otherwise edit it to fit the one project that is open.
#pragma warning disable IDE0005 // Using directive is unnecessary.
global using System.Collections;
global using System.Globalization;
global using System.Reflection;
global using System.Runtime.CompilerServices;
global using HarmonyLib;
global using RimWorld;
global using UnityEngine;
global using Verse;
#if USE_LABORATORY
global using ilyvion.Laboratory;
global using ilyvion.Laboratory.Coroutines;
global using Coroutine = System.Collections.Generic.IEnumerable<ilyvion.Laboratory.Coroutines.IResumeCondition>;
#if !v1_7_OR_GREATER
// Unity's mscorlib has an unrelated public System.Threading.Lock.
global using Lock = ilyvion.Laboratory.Lock;
#endif
#endif
#pragma warning restore IDE0005 // Using directive is unnecessary.
