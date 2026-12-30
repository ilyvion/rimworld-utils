// Diagnostics.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;

namespace LanguageDataGenerator;

internal static class Diagnostics
{
    private const string Category = "LanguageData";

    public static readonly DiagnosticDescriptor MalformedFile = new(
        id: "LD0001",
        title: "Language file could not be read",
        messageFormat: "Language file '{0}' could not be read: {1}",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor DuplicateKey = new(
        id: "LD0002",
        title: "Duplicate translation key",
        messageFormat: "Translation key '{0}' is already defined in '{1}'; this definition is ignored",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor MalformedParamsComment = new(
        id: "LD0003",
        title: "Malformed params comment",
        messageFormat: "Could not understand '{0}' in the params comment of '{1}'; expected entries like '{{0}}: name'",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor UnknownPlaceholder = new(
        id: "LD0004",
        title: "Params comment names a placeholder the text doesn't use",
        messageFormat: "The params comment of '{0}' names placeholder '{{{1}}}', which its text doesn't use",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor MisplacedDirective = new(
        id: "LD0005",
        title: "Misplaced or unknown LanguageData directive",
        messageFormat: "LanguageData directive '{0}' is ignored: {1}",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor DuplicateParameterName = new(
        id: "LD0006",
        title: "Duplicate parameter name",
        messageFormat: "The params comment of '{0}' gives the name '{1}' to more than one placeholder",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor MalformedGroupComment = new(
        id: "LD0007",
        title: "Malformed group comment",
        messageFormat: "Group comment '{0}' is ignored: {1}",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor MissingGroupKey = new(
        id: "LD0008",
        title: "Key group has no key for an enum member",
        messageFormat: "Key group '{0}' has no key '{1}' for {2}; add the key, or list the member after 'except' if it has none on purpose",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor GroupPlaceholderMismatch = new(
        id: "LD0009",
        title: "Key group's keys have different placeholders or parameter names",
        messageFormat: "Key group '{0}' is ignored: {1}",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor GroupNameTaken = new(
        id: "LD0010",
        title: "Key group's name is taken",
        messageFormat: "Key group '{0}' is ignored: its name '{1}' is already a key or another group; give it another name with 'as'",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor NoKeys = new(
        id: "LD0011",
        title: "No translation keys found",
        messageFormat: "UseLanguageData is on, but {0}, so LanguageData is empty; check LanguageDataDir and the project's LanguageDataFile items",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor UnknownExceptMember = new(
        id: "LD0012",
        title: "Key group excepts a name that isn't an enum member",
        messageFormat: "Key group '{0}' lists '{1}' after 'except', which is not a member of '{2}'",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor ParamsCommentWithoutKey = new(
        id: "LD0013",
        title: "Params comment has no key after it",
        messageFormat: "Params comment '{0}' is ignored: no key comes after it",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor RawKey = new(
        id: "LD0014",
        title: "Translation key written as a string",
        messageFormat: "'{0}' is a translation key; use its LanguageData member, or its LanguageData.Keys constant where an API takes a key, so that renaming the key is a compile error",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    // Info: a project that can't see the enum leaves the group out on purpose.
    public static readonly DiagnosticDescriptor UnusableGroupEnum = new(
        id: "LD0015",
        title: "Key group's enum can't be used in this project",
        messageFormat: "Key group '{0}' is left out of this project: {1}",
        category: Category,
        defaultSeverity: DiagnosticSeverity.Info,
        isEnabledByDefault: true
    );
}
