using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Operations;

namespace LaboratoryVersionAnalyzer;

/// <summary>
/// Reports uses of ilyvion's Laboratory API that is newer than the version the mod's
/// VersionCheckDef asks for, going by the API's <c>[SinceVersion]</c> attributes, and mods that use
/// the Laboratory without such a def.
/// </summary>
[DiagnosticAnalyzer(LanguageNames.CSharp)]
public sealed class SinceVersionAnalyzer : DiagnosticAnalyzer
{
    internal const string SinceVersionAttribute = "ilyvion.Laboratory.SinceVersionAttribute";

    public static readonly DiagnosticDescriptor NewerThanDeclared = new(
        id: "LAB0001",
        title: "Laboratory API is newer than the version the mod's VersionCheckDef asks for",
        messageFormat: "'{0}' was added in ilyvion's Laboratory {1}, but the mod's VersionCheckDef only asks for {2}; raise it to {1}, so that players with an older version are told to update",
        category: "Laboratory",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public static readonly DiagnosticDescriptor NoVersionCheckDef = new(
        id: "LAB0002",
        title: "Mod uses ilyvion's Laboratory without a VersionCheckDef",
        messageFormat: "The mod uses ilyvion's Laboratory, but none of its Defs files has an ilyvion.Laboratory.VersionCheckDef with the Laboratory version it needs; add one, so that players with an older version are told to update",
        category: "Laboratory",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true,
        customTags: WellKnownDiagnosticTags.CompilationEnd
    );

    public override ImmutableArray<DiagnosticDescriptor> SupportedDiagnostics { get; } =
    [NewerThanDeclared, NoVersionCheckDef];

    public override void Initialize(AnalysisContext context)
    {
        // Generated code, such as T4 output, ships with the mod too.
        context.ConfigureGeneratedCodeAnalysis(
            GeneratedCodeAnalysisFlags.Analyze | GeneratedCodeAnalysisFlags.ReportDiagnostics
        );
        context.EnableConcurrentExecution();
        context.RegisterCompilationStartAction(static start =>
        {
            if (
                start.Compilation.GetTypeByMetadataName(SinceVersionAttribute) is not { } attribute
                // The Laboratory itself
                || SymbolEqualityComparer.Default.Equals(
                    attribute.ContainingAssembly,
                    start.Compilation.Assembly
                )
            )
            {
                return;
            }

            if (
                DeclaredVersion.Read(start.Options.AdditionalFiles, start.CancellationToken)
                is not { } declared
            )
            {
                start.RegisterCompilationEndAction(static end =>
                    end.ReportDiagnostic(Diagnostic.Create(NoVersionCheckDef, Location.None))
                );
                return;
            }

            var checker = new Checker(attribute, declared);
            start.RegisterSyntaxNodeAction(
                checker.CheckName,
                SyntaxKind.IdentifierName,
                SyntaxKind.GenericName
            );
            start.RegisterOperationAction(
                checker.CheckUnnamedUse,
                OperationKind.ObjectCreation,
                OperationKind.Invocation,
                OperationKind.PropertyReference,
                OperationKind.Conversion,
                OperationKind.Binary,
                OperationKind.Unary,
                OperationKind.Increment,
                OperationKind.Decrement,
                OperationKind.CompoundAssignment
            );
            start.RegisterSymbolAction(
                checker.CheckOverride,
                SymbolKind.Method,
                SymbolKind.Property,
                SymbolKind.Event
            );
        });
    }

    private sealed class Checker(INamedTypeSymbol attribute, Version declared)
    {
        /// <summary>Checks a type or member that the code names.</summary>
        public void CheckName(SyntaxNodeAnalysisContext context)
        {
            var name = (SimpleNameSyntax)context.Node;
            if (
                name.IsVar
                || name.IsPartOfStructuredTrivia()
                || name.FirstAncestorOrSelf<UsingDirectiveSyntax>() != null
            )
            {
                return;
            }

            var model = context.SemanticModel;
            var symbol = model.GetSymbolInfo(name, context.CancellationToken).Symbol;
            if (
                symbol
                    is not (
                        INamedTypeSymbol
                        or IMethodSymbol
                        or IPropertySymbol
                        or IFieldSymbol
                        or IEventSymbol
                    )
                || RequiredVersion(symbol) is not { } required
                || required <= declared
                || IsCompiledAway(name, symbol, context)
            )
            {
                return;
            }

            // In Type.Member, a type that is too new is reported at its own name.
            if (
                name.Parent is MemberAccessExpressionSyntax access
                && access.Name == name
                && symbol.ContainingType is { } containingType
                && SymbolEqualityComparer.Default.Equals(
                    model.GetSymbolInfo(access.Expression, context.CancellationToken).Symbol,
                    containingType
                )
                && OwnVersion(symbol) is var own
                && (own == null || own <= declared)
            )
            {
                return;
            }

            Report(context.ReportDiagnostic, symbol, required, name.GetLocation());
        }

        /// <summary>
        /// Checks members used without their name in the code: constructors, indexers, operators,
        /// conversions and calls the compiler adds.
        /// </summary>
        public void CheckUnnamedUse(OperationAnalysisContext context)
        {
            ISymbol? symbol = context.Operation switch
            {
                IObjectCreationOperation creation => creation.Constructor,
                IInvocationOperation invocation
                    when invocation.IsImplicit
                        || invocation.TargetMethod.MethodKind == MethodKind.Constructor =>
                    invocation.TargetMethod,
                IPropertyReferenceOperation { Property.IsIndexer: true } reference =>
                    reference.Property,
                IConversionOperation conversion => conversion.OperatorMethod,
                IBinaryOperation binary => binary.OperatorMethod,
                IUnaryOperation unary => unary.OperatorMethod,
                IIncrementOrDecrementOperation increment => increment.OperatorMethod,
                ICompoundAssignmentOperation assignment => assignment.OperatorMethod,
                _ => null,
            };
            if (symbol == null)
            {
                return;
            }

            // `new Type()` names the type, which CheckName reports.
            var required =
                context.Operation.Syntax is ObjectCreationExpressionSyntax
                && symbol is IMethodSymbol { MethodKind: MethodKind.Constructor }
                    ? OwnVersion(symbol)
                    : RequiredVersion(symbol);
            if (required > declared)
            {
                Report(
                    context.ReportDiagnostic,
                    symbol,
                    required!,
                    context.Operation.Syntax.GetLocation()
                );
            }
        }

        /// <summary>Checks overrides, which an older version would never call.</summary>
        public void CheckOverride(SymbolAnalysisContext context)
        {
            ISymbol? overridden = context.Symbol switch
            {
                IMethodSymbol { AssociatedSymbol: null } method => method.OverriddenMethod,
                IPropertySymbol property => property.OverriddenProperty,
                IEventSymbol @event => @event.OverriddenEvent,
                _ => null,
            };
            if (overridden != null && OwnVersion(overridden) is { } required && required > declared)
            {
                Report(context.ReportDiagnostic, overridden, required, context.Symbol.Locations[0]);
            }
        }

        private void Report(
            Action<Diagnostic> report,
            ISymbol symbol,
            Version required,
            Location location
        ) =>
            report(
                Diagnostic.Create(
                    NewerThanDeclared,
                    location,
                    symbol.ToDisplayString(SymbolDisplayFormat.CSharpShortErrorMessageFormat),
                    required,
                    declared
                )
            );

        /// <summary>The version that has the symbol and every type it is nested in.</summary>
        private Version? RequiredVersion(ISymbol symbol)
        {
            Version? required = null;
            for (
                var current = Definition(symbol);
                current != null;
                current = current.ContainingType
            )
            {
                if (OwnVersion(current) is { } version && (required == null || version > required))
                {
                    required = version;
                }
            }
            return required;
        }

        private Version? OwnVersion(ISymbol symbol)
        {
            foreach (var data in Definition(symbol).GetAttributes())
            {
                if (
                    SymbolEqualityComparer.Default.Equals(data.AttributeClass, attribute)
                    && data.ConstructorArguments is { Length: 3 } arguments
                    && arguments[0].Value is int major
                    && arguments[1].Value is int minor
                    && arguments[2].Value is int build
                )
                {
                    return new Version(major, minor, build);
                }
            }
            return null;
        }

        private static ISymbol Definition(ISymbol symbol) =>
            symbol is IMethodSymbol { ReducedFrom: { } extension }
                ? extension
                : symbol.OriginalDefinition;

        /// <summary>
        /// Whether the compiled mod has no trace of this use: it is inside <c>nameof</c>, or it is
        /// a constant or the type a constant is read from.
        /// </summary>
        private static bool IsCompiledAway(
            SimpleNameSyntax name,
            ISymbol symbol,
            SyntaxNodeAnalysisContext context
        )
        {
            if (IsInlinedConstant(symbol))
            {
                return true;
            }

            for (
                SyntaxNode? node = name;
                node is ExpressionSyntax or ArgumentSyntax or ArgumentListSyntax;
                node = node.Parent
            )
            {
                if (
                    node
                        is InvocationExpressionSyntax
                        {
                            Expression: IdentifierNameSyntax { Identifier.ValueText: "nameof" }
                        }
                    && context
                        .SemanticModel.GetConstantValue(node, context.CancellationToken)
                        .HasValue
                )
                {
                    return true;
                }
            }

            if (symbol is not INamedTypeSymbol)
            {
                return false;
            }

            SyntaxNode qualified =
                name.Parent is MemberAccessExpressionSyntax qualifier && qualifier.Name == name
                    ? qualifier
                    : name;
            return qualified.Parent is MemberAccessExpressionSyntax access
                && access.Expression == qualified
                && context.SemanticModel.GetSymbolInfo(access, context.CancellationToken).Symbol
                    is { } member
                && IsInlinedConstant(member);
        }

        // An enum member is inlined as well, but an older version doesn't know its value.
        private static bool IsInlinedConstant(ISymbol symbol) =>
            symbol is IFieldSymbol { IsConst: true, ContainingType.TypeKind: not TypeKind.Enum };
    }
}
