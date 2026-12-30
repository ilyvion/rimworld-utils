// Diagnostics.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;

namespace TaggedUnions;

internal static class Diagnostics
{
    public static readonly DiagnosticDescriptor UnionMustBeAbstract = new(
        id: "TU0001",
        title: "Tagged union base must be abstract",
        messageFormat: "Type '{0}' is marked [TaggedUnion] but is not abstract",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor UnionMustBePartial = new(
        id: "TU0002",
        title: "Tagged union base must be partial",
        messageFormat: "Type '{0}' is marked [TaggedUnion] but is not declared partial",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor CaseMustBeSealed = new(
        id: "TU0003",
        title: "Tagged union case must be sealed",
        messageFormat: "Case '{0}' of tagged union '{1}' must be declared sealed",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor CaseAmbiguousConstructor = new(
        id: "TU0004",
        title: "Tagged union case has an ambiguous constructor",
        messageFormat: "Case '{0}' of tagged union '{1}' must declare exactly one public constructor (found {2})",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor OperatorSignatureCollision = new(
        id: "TU0005",
        title: "Tagged union cases produce colliding implicit operators",
        messageFormat: "Cases '{0}' and '{1}' of tagged union '{2}' would both generate an implicit operator from '{3}'",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor UnionMustBeClass = new(
        id: "TU0006",
        title: "Tagged union base must be a non-record class",
        messageFormat: "Type '{0}' is marked [TaggedUnion] but is not a non-record class",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor NoCasesFound = new(
        id: "TU0007",
        title: "Tagged union has no cases",
        messageFormat: "Type '{0}' is marked [TaggedUnion] but has no nested classes deriving directly from it",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor ImplicitOperatorNotAllowed = new(
        id: "TU0008",
        title: "Cannot generate an implicit operator from this type",
        messageFormat: "Case '{0}' of tagged union '{1}' wraps type '{2}'; C# does not allow user-defined conversions from {3}, so no implicit operator was generated for this case. Add [TaggedUnions.NoImplicitOperator] to suppress this warning.",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor ShorthandCaseMustBePartial = new(
        id: "TU0009",
        title: "Tagged union case with a primary constructor must be partial",
        messageFormat: "Case '{0}' of tagged union '{1}' has a primary constructor, so it must be declared partial for its properties to be generated",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor CaseNameReserved = new(
        id: "TU0010",
        title: "Tagged union case has a reserved name",
        messageFormat: "Case '{0}' of tagged union '{1}' has a name that the generated Match and Switch methods use; rename the case",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor CaseParameterNameCollision = new(
        id: "TU0011",
        title: "Tagged union cases have the same parameter name",
        messageFormat: "Cases '{0}' and '{1}' of tagged union '{2}' would both be the parameter '{3}' of the generated Match and Switch methods; rename one of them",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor CaseMustNotBeGeneric = new(
        id: "TU0012",
        title: "Tagged union case must not be generic",
        messageFormat: "Case '{0}' of tagged union '{1}' has type parameters of its own, which Match and Switch can't know; declare them on the union instead",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Error,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor UnionConstructorMustBePrivate = new(
        id: "TU0013",
        title: "Tagged union has a constructor that is not private",
        messageFormat: "Tagged union '{0}' has a constructor that is not private, so a class outside it can derive from it, which Match and Switch throw on; declare a private constructor",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor NestedClassIsNotACase = new(
        id: "TU0014",
        title: "Class nested in a tagged union derives from it without being a case",
        messageFormat: "Class '{0}' derives from tagged union '{1}' but is not one of its cases, so Match and Switch throw on it; nest it directly in the union and derive it from '{2}'",
        category: "TaggedUnions",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );
}
