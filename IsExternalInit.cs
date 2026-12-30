// IsExternalInit.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

// A project's own IsExternalInit takes precedence over the ones in referenced assemblies whose
// internals it can see, which would otherwise be ambiguous (CS8356) for records and init setters.
namespace System.Runtime.CompilerServices;

internal static class IsExternalInit;
