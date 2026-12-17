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
}
