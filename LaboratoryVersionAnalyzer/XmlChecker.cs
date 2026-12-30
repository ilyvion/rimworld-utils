// XmlChecker.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Xml;
using System.Xml.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Text;

namespace LaboratoryVersionAnalyzer;

/// <summary>
/// Reports Laboratory types, fields and enum values in a mod's Defs and Patches that are newer than
/// the version the mod asks for. Types are recognized by their full name, in an element's name or a
/// <c>Class</c> attribute. Names that don't resolve are skipped.
/// </summary>
internal sealed class XmlChecker(Compilation compilation, Version declared)
{
    /// <summary>Metadata that marks the AdditionalFiles to check.</summary>
    public const string FileMetadata = "build_metadata.AdditionalFiles.LaboratoryXml";

    private const string LaboratoryNamespace = "ilyvion.Laboratory.";

    private readonly Lazy<(IAssemblySymbol Laboratory, SinceVersions Versions)?> _laboratory = new(
        () =>
            ReadLaboratory(compilation)
    );

    public void Check(AdditionalFileAnalysisContext context)
    {
        var file = context.AdditionalFile;
        if (
            !context
                .Options.AnalyzerConfigOptionsProvider.GetOptions(file)
                .TryGetValue(FileMetadata, out var isChecked)
            || !string.Equals(isChecked, "true", StringComparison.OrdinalIgnoreCase)
            || file.GetText(context.CancellationToken) is not { } source
        )
        {
            return;
        }

        var text = source.ToString();
        if (!text.Contains(LaboratoryNamespace))
        {
            return;
        }

        XDocument document;
        try
        {
            document = XDocument.Parse(text, LoadOptions.SetLineInfo);
        }
        catch (XmlException)
        {
            // The game reports malformed files itself.
            return;
        }

        if (document.Root is { } root && _laboratory.Value is var (laboratory, versions))
        {
            new FileWalker(context, source, laboratory, versions, declared).Visit(
                root,
                null,
                declared
            );
        }
    }

    /// <summary>
    /// The Laboratory with its private members, which a compilation leaves out by default. The game
    /// sets private fields from XML too.
    /// </summary>
    private static (IAssemblySymbol, SinceVersions)? ReadLaboratory(Compilation compilation) =>
        CSharpCompilation
            .Create(
                "LaboratoryXml",
                references: compilation.References,
                options: new CSharpCompilationOptions(
                    OutputKind.DynamicallyLinkedLibrary,
                    metadataImportOptions: MetadataImportOptions.All
                )
            )
            .GetTypeByMetadataName(SinceVersionAnalyzer.SinceVersionAttribute)
            is { } attribute
            ? (attribute.ContainingAssembly, new SinceVersions(attribute))
            : null;

    private sealed class FileWalker(
        AdditionalFileAnalysisContext context,
        SourceText source,
        IAssemblySymbol laboratory,
        SinceVersions versions,
        Version declared
    )
    {
        /// <param name="element">The element to check, with everything in it.</param>
        /// <param name="type">The type of the field or list the element is a value of, if known.</param>
        /// <param name="accepted">
        /// The declared version, or that of an enclosing element that was reported already.
        /// </param>
        public void Visit(XElement element, ITypeSymbol? type, Version accepted)
        {
            context.CancellationToken.ThrowIfCancellationRequested();

            var classAttribute = element.Attribute("Class");
            if (classAttribute != null)
            {
                type = FindType(classAttribute.Value.Trim());
                accepted = CheckNamedType(type, classAttribute, "Class".Length, accepted);
            }
            else if (FindType(element.Name.LocalName) is { } named)
            {
                type = named;
                accepted = CheckNamedType(type, element, element.Name.LocalName.Length, accepted);
            }

            type = WithoutNullable(type);
            if (type is { TypeKind: TypeKind.Enum })
            {
                CheckEnumValues(element, type, accepted);
                return;
            }

            var itemType = ItemType(type);
            foreach (var child in element.Elements())
            {
                if (itemType != null)
                {
                    Visit(child, itemType, accepted);
                }
                else if (type != null && FindField(type, child.Name.LocalName) is { } field)
                {
                    VisitField(child, field, accepted);
                }
                else
                {
                    Visit(child, null, accepted);
                }
            }
        }

        private void VisitField(XElement element, IFieldSymbol field, Version accepted)
        {
            var required = versions.Own(field);
            if (required > accepted)
            {
                // Tells versions without the field to skip the element
                if (
                    string.Equals(
                        element.Attribute("IgnoreIfNoMatchingField")?.Value,
                        "true",
                        StringComparison.OrdinalIgnoreCase
                    )
                )
                {
                    return;
                }
                Report(field, required!, element, element.Name.LocalName.Length);
                accepted = required!;
            }
            Visit(element, field.Type, accepted);
        }

        private Version CheckNamedType(
            ITypeSymbol? type,
            IXmlLineInfo position,
            int length,
            Version accepted
        )
        {
            if (type == null || versions.Required(type) is not { } required || required <= accepted)
            {
                return accepted;
            }
            Report(type, required, position, length);
            return required;
        }

        /// <summary>Checks one value, or several separated by commas or in list items.</summary>
        private void CheckEnumValues(XElement element, ITypeSymbol type, Version accepted)
        {
            if (element.HasElements)
            {
                foreach (var item in element.Elements())
                {
                    CheckEnumValues(item, type, accepted);
                }
                return;
            }

            foreach (var name in element.Value.Split(','))
            {
                if (
                    type.GetMembers(name.Trim()).OfType<IFieldSymbol>().FirstOrDefault()
                        is { } value
                    && versions.Own(value) is { } required
                    && required > accepted
                )
                {
                    Report(value, required, element, element.Name.LocalName.Length);
                }
            }
        }

        private INamedTypeSymbol? FindType(string name) =>
            name.StartsWith(LaboratoryNamespace, StringComparison.Ordinal)
                ? laboratory.GetTypeByMetadataName(name)
                : null;

        /// <summary>Finds a field as the game does, which prefers a name with the same case.</summary>
        private static IFieldSymbol? FindField(ITypeSymbol type, string name)
        {
            IFieldSymbol? otherCase = null;
            for (ITypeSymbol? current = type; current != null; current = current.BaseType)
            {
                foreach (var field in current.GetMembers().OfType<IFieldSymbol>())
                {
                    if (field.IsStatic)
                    {
                        continue;
                    }
                    if (field.Name == name)
                    {
                        return field;
                    }
                    if (string.Equals(field.Name, name, StringComparison.OrdinalIgnoreCase))
                    {
                        otherCase ??= field;
                    }
                }
            }
            return otherCase;
        }

        private static ITypeSymbol? WithoutNullable(ITypeSymbol? type) =>
            type
                is INamedTypeSymbol
                {
                    OriginalDefinition.SpecialType: SpecialType.System_Nullable_T
                } nullable
                ? nullable.TypeArguments[0]
                : type;

        /// <summary>The type of the items if the type is a list.</summary>
        private static ITypeSymbol? ItemType(ITypeSymbol? type) =>
            type switch
            {
                IArrayTypeSymbol array => array.ElementType,
                INamedTypeSymbol { TypeArguments.Length: 1 } collection
                    when collection.AllInterfaces.Any(i =>
                        i.OriginalDefinition.SpecialType
                        == SpecialType.System_Collections_Generic_ICollection_T
                    ) => collection.TypeArguments[0],
                _ => null,
            };

        private void Report(ISymbol symbol, Version required, IXmlLineInfo position, int length)
        {
            var line = position.LineNumber - 1;
            var column = position.LinePosition - 1;
            var start = Math.Min(source.Lines[line].Start + column, source.Length);
            context.ReportDiagnostic(
                Diagnostic.Create(
                    SinceVersionAnalyzer.XmlNewerThanDeclared,
                    Location.Create(
                        context.AdditionalFile.Path,
                        new TextSpan(start, Math.Min(length, source.Length - start)),
                        new LinePositionSpan(new(line, column), new(line, column + length))
                    ),
                    symbol.ToDisplayString(SymbolDisplayFormat.CSharpShortErrorMessageFormat),
                    required,
                    declared
                )
            );
        }
    }
}
