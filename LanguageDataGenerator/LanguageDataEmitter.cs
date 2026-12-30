// LanguageDataEmitter.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

namespace LanguageDataGenerator;

/// <summary>Builds the <c>LanguageData</c> class from parsed language files.</summary>
/// <remarks>
/// The convert-langdata skill's script parses this output line by line: one member per line,
/// <c>class</c>, <c>{</c> and <c>}</c> on lines of their own, a <see cref="GroupComment"/> line
/// before each key group's method, and a <see cref="LeftOutGroupComment"/> line for each LD0015.
/// </remarks>
internal static class LanguageDataEmitter
{
    public const string ClassName = "LanguageData";
    public const string KeysClassName = "Keys";

    /// <summary>The member name of a key that also has child keys.</summary>
    public const string SelfName = "Self";

    // A member with one of these names hides object's, which is warning CS0108.
    private static readonly string[] ObjectMembers =
    [
        nameof(Equals),
        nameof(GetHashCode),
        nameof(GetType),
        nameof(MemberwiseClone),
        nameof(ReferenceEquals),
        nameof(ToString),
    ];

    // The JIT's own size limit leaves out wrappers with several or labelled arguments.
    private const string AggressiveInlining =
        "[global::System.Runtime.CompilerServices.MethodImpl(global::System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]";

    // RimWorld's placeholders: {0} or {NAME}, optionally followed by _subsymbol ({PAWN_labelShort}).
    private static readonly Regex Placeholder = new(
        @"\{([A-Za-z0-9]+)(?:_[^{}]*)?\}",
        RegexOptions.CultureInvariant
    );

    /// <summary>The comment line before a key group's method, read by the convert-langdata script.</summary>
    public const string GroupComment = "// LanguageData group:";

    /// <summary>
    /// The comment line at the top of the output for each enum that keeps a key group out of the
    /// project, read by the convert-langdata script.
    /// </summary>
    public const string LeftOutGroupComment = "// LanguageData left out:";

    private sealed class Node(string name)
    {
        public string Name { get; } = name;
        public string Identifier { get; set; } = "";
        public LanguageEntry? Entry { get; set; }
        public GroupPlan? Group { get; set; }
        public string SelfIdentifier { get; set; } = "";
        public List<Node> Children { get; } = [];
        public Dictionary<string, Node> ChildrenByName { get; } = new(StringComparer.Ordinal);
    }

    private sealed class GroupPlan(KeyGroup group, List<EnumModel> enums, List<string> holeNames)
    {
        public KeyGroup Group { get; } = group;

        /// <summary>Each hole's enum.</summary>
        public List<EnumModel> Enums { get; } = enums;

        /// <summary>Each hole's parameter name.</summary>
        public List<string> HoleNames { get; } = holeNames;

        public string[] Path { get; set; } = [];

        /// <summary>One per enum member combination that has a key: a member name per hole.</summary>
        public List<(string[] Members, LanguageEntry Entry)> Arms { get; } = [];

        /// <summary>The keys' placeholder parameters, after the enum parameters.</summary>
        public List<Parameter> Parameters { get; set; } = [];

        /// <summary>Reported only when the group is generated.</summary>
        public List<Diagnostic> Diagnostics { get; } = [];
    }

    private sealed class Parameter(string name, string? label)
    {
        public string Name { get; set; } = name;

        /// <summary>The name a params comment gives, as <see cref="Name"/> starts out; or null.</summary>
        public string? GivenName { get; set; }

        /// <summary>The placeholder name the argument is labelled with, for named placeholders.</summary>
        public string? Label { get; } = label;

        public string Placeholder { get; set; } = "";
    }

    public static string Emit(
        IReadOnlyList<LanguageFile> files,
        IReadOnlyList<string> defaultStripPrefixes,
        string? @namespace,
        IReadOnlyList<EnumResolution> enums,
        List<Diagnostic> diagnostics
    )
    {
        var entries = new List<(LanguageEntry Entry, string[] Path)>();
        var seen = new Dictionary<string, LanguageEntry>(StringComparer.Ordinal);
        foreach (var file in files)
        {
            var prefixes = file.StripPrefixes ?? defaultStripPrefixes;
            foreach (var entry in file.Entries)
            {
                if (seen.TryGetValue(entry.Key, out var first))
                {
                    diagnostics.Add(
                        Diagnostic.Create(
                            Diagnostics.DuplicateKey,
                            entry.Location,
                            entry.Key,
                            first.Location.GetLineSpan().Path
                        )
                    );
                    continue;
                }
                seen.Add(entry.Key, entry);
                entries.Add((entry, Strip(entry.Key, prefixes).Split('.')));
            }
        }

        // A file that can't be read is already reported, and is the likelier cause.
        if (seen.Count == 0 && diagnostics.All(d => d.Id != Diagnostics.MalformedFile.Id))
        {
            diagnostics.Add(
                Diagnostic.Create(
                    Diagnostics.NoKeys,
                    Location.None,
                    files.Count == 0
                        ? "no language file was found"
                        : $"no key was found in the language files ({files.Count})"
                )
            );
        }

        var qualifiedRoot = string.IsNullOrEmpty(@namespace)
            ? $"global::{ClassName}"
            : $"global::{@namespace}.{ClassName}";

        var keysRoot = new Node(ClassName);
        foreach (var (entry, path) in entries)
        {
            Insert(keysRoot, path).Entry = entry;
        }
        AssignIdentifiers(keysRoot, [ClassName, KeysClassName]);
        var keyConsts = new Dictionary<LanguageEntry, string>();
        CollectKeyConsts(keysRoot, $"{qualifiedRoot}.{KeysClassName}", keyConsts);

        var plans = new List<GroupPlan>();
        foreach (var file in files)
        {
            foreach (var group in file.Groups)
            {
                var plan = PlanGroup(
                    group,
                    file.StripPrefixes ?? defaultStripPrefixes,
                    seen,
                    enums,
                    diagnostics
                );
                if (plan != null)
                {
                    plans.Add(plan);
                }
            }
        }
        var root = BuildTranslationTree(entries, plans, diagnostics);
        foreach (var plan in plans)
        {
            diagnostics.AddRange(plan.Diagnostics);
        }
        AssignIdentifiers(root, [ClassName, KeysClassName]);

        var sb = new StringBuilder();
        sb.AppendLine("// <auto-generated/>");
        sb.AppendLine("#nullable enable");
        foreach (var unusable in diagnostics.Where(d => d.Id == Diagnostics.UnusableGroupEnum.Id))
        {
            // A group's pattern can span several lines.
            var message = Regex.Replace(
                unusable.GetMessage(CultureInfo.InvariantCulture),
                @"\s+",
                " "
            );
            sb.AppendLine($"{LeftOutGroupComment} {message}");
        }
        var indent = 0;
        if (!string.IsNullOrEmpty(@namespace))
        {
            sb.AppendLine($"namespace {@namespace}");
            sb.AppendLine("{");
            indent++;
        }

        Line(sb, indent, "/// <summary>The mod's Keyed translations.</summary>");
        Line(sb, indent, $"internal static partial class {ClassName}");
        Line(sb, indent, "{");
        Line(sb, indent + 1, "/// <summary>The mod's Keyed translation keys.</summary>");
        Line(sb, indent + 1, $"internal static class {KeysClassName}");
        Line(sb, indent + 1, "{");
        EmitKeyMembers(sb, indent + 2, keysRoot);
        Line(sb, indent + 1, "}");
        EmitTranslationMembers(sb, indent + 1, root, keyConsts, diagnostics);
        Line(sb, indent, "}");

        if (!string.IsNullOrEmpty(@namespace))
        {
            sb.AppendLine("}");
        }
        return sb.ToString();
    }

    private static string Strip(string key, IReadOnlyList<string> prefixes)
    {
        string? longest = null;
        foreach (var prefix in prefixes)
        {
            if (
                key.Length > prefix.Length
                && key.StartsWith(prefix, StringComparison.Ordinal)
                && (longest == null || prefix.Length > longest.Length)
            )
            {
                longest = prefix;
            }
        }
        return longest == null ? key : key.Substring(longest.Length);
    }

    /// <summary>Returns the node at <paramref name="segments"/>, creating it and its parents.</summary>
    private static Node Insert(Node root, string[] segments)
    {
        var node = root;
        foreach (var segment in segments)
        {
            if (!node.ChildrenByName.TryGetValue(segment, out var child))
            {
                child = new Node(segment);
                node.ChildrenByName.Add(segment, child);
                node.Children.Add(child);
            }
            node = child;
        }
        return node;
    }

    private static void CollectKeyConsts(
        Node node,
        string path,
        Dictionary<LanguageEntry, string> keyConsts
    )
    {
        if (node.Entry != null)
        {
            keyConsts[node.Entry] =
                node.Children.Count > 0 ? $"{path}.{node.SelfIdentifier}" : path;
        }
        foreach (var child in node.Children)
        {
            CollectKeyConsts(child, $"{path}.{child.Identifier}", keyConsts);
        }
    }

    /// <summary>
    /// Builds the translation members' tree: the keys no group covers, and the groups. A group
    /// whose name is taken is dropped, with its keys back in the tree.
    /// </summary>
    private static Node BuildTranslationTree(
        List<(LanguageEntry Entry, string[] Path)> entries,
        List<GroupPlan> plans,
        List<Diagnostic> diagnostics
    )
    {
        while (true)
        {
            var root = new Node(ClassName);
            var covered = new HashSet<LanguageEntry>(
                plans.SelectMany(p => p.Arms.Select(a => a.Entry))
            );
            foreach (var (entry, path) in entries)
            {
                if (!covered.Contains(entry))
                {
                    Insert(root, path).Entry = entry;
                }
            }
            var taken = new List<GroupPlan>();
            foreach (var plan in plans)
            {
                var node = Insert(root, plan.Path);
                if (node.Entry != null || node.Group != null)
                {
                    taken.Add(plan);
                }
                else
                {
                    node.Group = plan;
                }
            }
            if (taken.Count == 0)
            {
                return root;
            }
            foreach (var plan in taken)
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.GroupNameTaken,
                        plan.Group.Location,
                        plan.Group.Pattern,
                        string.Join(".", plan.Path)
                    )
                );
                plans.Remove(plan);
            }
        }
    }

    /// <summary>
    /// Matches a group's enum members to keys; null when the project can't see one of its enums,
    /// or when it can't be generated.
    /// </summary>
    private static GroupPlan? PlanGroup(
        KeyGroup group,
        IReadOnlyList<string> prefixes,
        Dictionary<string, LanguageEntry> seen,
        IReadOnlyList<EnumResolution> enums,
        List<Diagnostic> diagnostics
    )
    {
        var resolutions = group
            .Holes.Select(h => enums.First(e => e.RequestedName == h.TypeName))
            .ToList();
        var models = resolutions.Select(r => r.Model).OfType<EnumModel>().ToList();
        if (models.Count < resolutions.Count)
        {
            foreach (var unusable in resolutions.Where(r => r.Model == null).Distinct())
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.UnusableGroupEnum,
                        group.Location,
                        group.Pattern,
                        unusable.Problem
                    )
                );
            }
            return null;
        }
        foreach (var (hole, model) in group.Holes.Zip(models, (h, m) => (h, m)))
        {
            foreach (var name in hole.Except.Distinct(StringComparer.Ordinal))
            {
                if (model.Members.All(m => m.Name != name))
                {
                    diagnostics.Add(
                        Diagnostic.Create(
                            Diagnostics.UnknownExceptMember,
                            group.Location,
                            group.Pattern,
                            name,
                            hole.TypeName
                        )
                    );
                }
            }
        }

        var holeNames = group
            .Holes.Select(h =>
            {
                var name = h.Name.TrimStart('@');
                return IsKeyword(name) ? "@" + name : name;
            })
            .ToList();
        var plan = new GroupPlan(group, models, holeNames);

        // Per hole, per enum value (aliases share one), the member names that may name its key.
        var values = group
            .Holes.Select(
                (hole, i) =>
                    (IReadOnlyList<string[]>)
                        models[i]
                            .Members.Where(m => !hole.Except.Contains(m.Name))
                            .GroupBy(m => m.Value, StringComparer.Ordinal)
                            .Select(g => g.Select(m => m.Name).ToArray())
                            .ToList()
            )
            .ToList();
        foreach (var combination in Product(values))
        {
            var found = Product(combination)
                .Select(names => (Names: names, Key: BuildKey(group, names)))
                .FirstOrDefault(c => seen.ContainsKey(c.Key));
            if (found.Names != null)
            {
                plan.Arms.Add((found.Names, seen[found.Key]));
                continue;
            }
            var first = combination.Select(c => c[0]).ToArray();
            plan.Diagnostics.Add(
                Diagnostic.Create(
                    Diagnostics.MissingGroupKey,
                    group.Location,
                    group.Pattern,
                    BuildKey(group, first),
                    string.Join(" and ", first.Select((m, i) => $"{group.Holes[i].TypeName}.{m}"))
                )
            );
        }
        if (plan.Arms.Count == 0)
        {
            diagnostics.AddRange(plan.Diagnostics);
            return null;
        }

        var firstKey = plan.Arms[0].Entry.Key;
        var parameters = NamedParameters(plan.Arms[0].Entry, plan.Diagnostics);
        foreach (var (_, entry) in plan.Arms.Skip(1))
        {
            var others = NamedParameters(entry, plan.Diagnostics);
            string? mismatch = null;
            if (!SamePlaceholders(parameters, others))
            {
                mismatch = $"'{firstKey}' and '{entry.Key}' have different placeholders";
            }
            else if (!TakeGivenNames(parameters, others))
            {
                mismatch =
                    $"the params comments name the placeholders differently at '{entry.Key}' than at the keys before it";
            }
            if (mismatch != null)
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.GroupPlaceholderMismatch,
                        group.Location,
                        group.Pattern,
                        mismatch
                    )
                );
                diagnostics.AddRange(
                    plan.Diagnostics.Where(d => d.Id == Diagnostics.MissingGroupKey.Id)
                );
                return null;
            }
        }
        MakeNamesValid(parameters, holeNames.Select(n => n.TrimStart('@')));
        plan.Parameters = parameters;
        plan.Path = group.Name?.Split('.') ?? DefaultGroupPath(group, prefixes, models);
        return plan;
    }

    /// <summary>
    /// Whether two keys take the same arguments. The order of named placeholders doesn't matter,
    /// since their arguments are labelled.
    /// </summary>
    private static bool SamePlaceholders(List<Parameter> first, List<Parameter> second) =>
        first.Count == second.Count
        && first.All(p => second.Any(o => o.Placeholder == p.Placeholder));

    /// <summary>
    /// Adds the names that params comments give in <paramref name="others"/> to
    /// <paramref name="parameters"/>; false when they contradict the names already there.
    /// </summary>
    private static bool TakeGivenNames(List<Parameter> parameters, List<Parameter> others)
    {
        foreach (var other in others.Where(o => o.GivenName != null))
        {
            var parameter = parameters.First(p => p.Placeholder == other.Placeholder);
            var sameName = parameters.FirstOrDefault(p => p.GivenName == other.GivenName);
            if (
                (parameter.GivenName ?? other.GivenName) != other.GivenName
                || (sameName ?? parameter) != parameter
            )
            {
                return false;
            }
            parameter.Name = parameter.GivenName = other.GivenName!;
        }
        return true;
    }

    private static string BuildKey(KeyGroup group, string[] members) =>
        string.Concat(group.Parts.Select(p => p.Text ?? members[p.Hole]));

    /// <summary>
    /// The pattern with its prefix stripped, each hole taken out of its segment, and the segments
    /// between the first and last hole left out.
    /// </summary>
    private static string[] DefaultGroupPath(
        KeyGroup group,
        IReadOnlyList<string> prefixes,
        List<EnumModel> models
    )
    {
        const char Hole = '\u0001';
        var template = string.Concat(group.Parts.Select(p => p.Text ?? Hole.ToString()));
        var segments = Strip(template, prefixes).Split('.');
        var first = Array.FindIndex(segments, s => s.IndexOf(Hole) >= 0);
        var last = Array.FindLastIndex(segments, s => s.IndexOf(Hole) >= 0);
        var path = new List<string>();
        for (var i = 0; i < segments.Length; i++)
        {
            var segment = segments[i];
            if (segment.IndexOf(Hole) >= 0)
            {
                segment = segment.Replace(Hole.ToString(), "");
            }
            else if (i > first && i < last)
            {
                continue;
            }
            if (segment.Length > 0)
            {
                path.Add(segment);
            }
        }
        if (path.Count == 0)
        {
            var typeName = models[0].FullName;
            path.Add(typeName.Substring(typeName.LastIndexOf('.') + 1));
        }
        return [.. path];
    }

    /// <summary>Every combination of one item from each list, in order.</summary>
    private static IEnumerable<T[]> Product<T>(IReadOnlyList<IReadOnlyList<T>> lists)
    {
        IEnumerable<T[]> result =
        [
            [],
        ];
        foreach (var list in lists)
        {
            var current = list;
            result = result.SelectMany(prefix =>
                current.Select(item => prefix.Append(item).ToArray())
            );
        }
        return result;
    }

    private static void AssignIdentifiers(Node node, IEnumerable<string> reserved)
    {
        var taken = new HashSet<string>(reserved.Concat(ObjectMembers), StringComparer.Ordinal);
        if ((node.Entry != null || node.Group != null) && node.Children.Count > 0)
        {
            node.SelfIdentifier = Unique(SelfName, taken);
        }
        foreach (var child in node.Children)
        {
            child.Identifier = Unique(ToIdentifier(child.Name), taken);
            // A member can't share its enclosing class's name.
            AssignIdentifiers(child, [child.Identifier]);
        }
    }

    private static string Unique(string name, HashSet<string> taken)
    {
        while (!taken.Add(name))
        {
            name += "_";
        }
        return name;
    }

    private static string ToIdentifier(string name)
    {
        var sb = new StringBuilder(name.Length + 1);
        foreach (var c in name)
        {
            sb.Append(char.IsLetterOrDigit(c) || c == '_' ? c : '_');
        }
        if (sb.Length == 0 || char.IsDigit(sb[0]))
        {
            sb.Insert(0, '_');
        }
        var identifier = sb.ToString();
        return IsKeyword(identifier) ? identifier + "_" : identifier;
    }

    private static bool IsKeyword(string identifier) =>
        SyntaxFacts.GetKeywordKind(identifier) != SyntaxKind.None;

    private static void EmitKeyMembers(StringBuilder sb, int indent, Node node)
    {
        if (node.Entry != null && node.Children.Count > 0)
        {
            EmitKeyConst(sb, indent, node.SelfIdentifier, node.Entry);
        }
        foreach (var child in node.Children)
        {
            if (child.Children.Count == 0)
            {
                EmitKeyConst(sb, indent, child.Identifier, child.Entry!);
                continue;
            }
            Line(sb, indent, $"internal static class {child.Identifier}");
            Line(sb, indent, "{");
            EmitKeyMembers(sb, indent + 1, child);
            Line(sb, indent, "}");
        }
    }

    private static void EmitKeyConst(
        StringBuilder sb,
        int indent,
        string identifier,
        LanguageEntry entry
    )
    {
        Summary(sb, indent, entry.Value);
        Line(
            sb,
            indent,
            $"internal const string {identifier} = {SymbolDisplay.FormatLiteral(entry.Key, true)};"
        );
    }

    private static void EmitTranslationMembers(
        StringBuilder sb,
        int indent,
        Node node,
        Dictionary<LanguageEntry, string> keyConsts,
        List<Diagnostic> diagnostics
    )
    {
        if (node.Children.Count > 0)
        {
            EmitMember(sb, indent, node, node.SelfIdentifier, keyConsts, diagnostics);
        }
        foreach (var child in node.Children)
        {
            if (child.Children.Count == 0)
            {
                EmitMember(sb, indent, child, child.Identifier, keyConsts, diagnostics);
                continue;
            }
            Line(sb, indent, $"internal static class {child.Identifier}");
            Line(sb, indent, "{");
            EmitTranslationMembers(sb, indent + 1, child, keyConsts, diagnostics);
            Line(sb, indent, "}");
        }
    }

    private static void EmitMember(
        StringBuilder sb,
        int indent,
        Node node,
        string identifier,
        Dictionary<LanguageEntry, string> keyConsts,
        List<Diagnostic> diagnostics
    )
    {
        if (node.Entry != null)
        {
            EmitTranslation(sb, indent, identifier, keyConsts[node.Entry], node.Entry, diagnostics);
        }
        else if (node.Group != null)
        {
            EmitGroup(sb, indent, identifier, node.Group, keyConsts);
        }
    }

    /// <summary>
    /// A method that picks the key with a <c>switch</c> on the enums; a value without a key (an
    /// <c>except</c> member, or a flags combination) translates the key the pattern spells out.
    /// </summary>
    private static void EmitGroup(
        StringBuilder sb,
        int indent,
        string identifier,
        GroupPlan plan,
        Dictionary<LanguageEntry, string> keyConsts
    )
    {
        var group = plan.Group;
        Line(
            sb,
            indent,
            $"{GroupComment} {string.Concat(group.Parts.Select(p => p.Text ?? "{}"))}"
        );
        Summary(
            sb,
            indent,
            string.Join(
                "\n",
                plan.Arms.Select(a =>
                    $"{string.Join(", ", a.Members)}: {a.Entry.Value.Replace("\r\n", "\n").Split('\n')[0]}"
                )
            )
        );
        for (var i = 0; i < plan.HoleNames.Count; i++)
        {
            Line(
                sb,
                indent,
                $"/// <param name=\"{plan.HoleNames[i].TrimStart('@')}\">Picks the key.</param>"
            );
        }
        EmitParameterDocs(sb, indent, plan.Parameters);

        string MemberPattern(int hole, string member) =>
            $"{plan.Enums[hole].FullName}.{(IsKeyword(member) ? "@" + member : member)}";
        var single = plan.HoleNames.Count == 1;
        var subject = single ? plan.HoleNames[0] : $"({string.Join(", ", plan.HoleNames)})";
        var arms = plan.Arms.Select(a =>
        {
            var pattern = single
                ? MemberPattern(0, a.Members[0])
                : $"({string.Join(", ", a.Members.Select((m, i) => MemberPattern(i, m)))})";
            return $"{pattern} => {keyConsts[a.Entry]}";
        });
        var fallback = string.Join(
            " + ",
            group.Parts.Select(p =>
                p.Text != null
                    ? SymbolDisplay.FormatLiteral(p.Text, true)
                    : $"{plan.HoleNames[p.Hole]}.ToString()"
            )
        );
        var key = $"{subject} switch {{ {string.Join(", ", arms)}, _ => {fallback} }}";

        var declaration = string.Join(
            ", ",
            plan.HoleNames.Select((n, i) => $"{plan.Enums[i].FullName} {n}")
                .Concat(plan.Parameters.Select(p => $"global::Verse.NamedArgument {p.Name}"))
        );
        var call =
            plan.Parameters.Count == 0
                ? $"global::Verse.Translator.Translate({key})"
                : $"global::Verse.TranslatorFormattedStringExtensions.Translate({key}, {Arguments(plan.Parameters)})";
        Line(
            sb,
            indent,
            $"internal static global::Verse.TaggedString {identifier}({declaration}) => {call};"
        );
    }

    private static void EmitParameterDocs(StringBuilder sb, int indent, List<Parameter> parameters)
    {
        foreach (var parameter in parameters)
        {
            Line(
                sb,
                indent,
                $"/// <param name=\"{parameter.Name.TrimStart('@')}\">Fills <c>{{{parameter.Placeholder}}}</c>.</param>"
            );
        }
    }

    private static string Arguments(List<Parameter> parameters) =>
        string.Join(
            ", ",
            parameters.Select(p =>
                p.Label == null
                    ? p.Name
                    : $"new global::Verse.NamedArgument({p.Name}.arg, {SymbolDisplay.FormatLiteral(p.Label, true)})"
            )
        );

    private static void EmitTranslation(
        StringBuilder sb,
        int indent,
        string identifier,
        string keyConst,
        LanguageEntry entry,
        List<Diagnostic> diagnostics
    )
    {
        var parameters = NamedParameters(entry, diagnostics);
        MakeNamesValid(parameters, []);
        Summary(sb, indent, entry.Value);
        if (parameters.Count == 0)
        {
            Line(
                sb,
                indent,
                $"internal static global::Verse.TaggedString {identifier} {{ {AggressiveInlining} get => global::Verse.Translator.Translate({keyConst}); }}"
            );
            return;
        }

        EmitParameterDocs(sb, indent, parameters);
        var declaration = string.Join(
            ", ",
            parameters.Select(p => $"global::Verse.NamedArgument {p.Name}")
        );
        Line(sb, indent, AggressiveInlining);
        Line(
            sb,
            indent,
            $"internal static global::Verse.TaggedString {identifier}({declaration}) => global::Verse.TranslatorFormattedStringExtensions.Translate({keyConst}, {Arguments(parameters)});"
        );
    }

    /// <summary>
    /// One parameter per argument slot up to the highest <c>{n}</c>; a slot no <c>{n}</c> uses
    /// takes the next named placeholder, and named placeholders left over come after. Each has the
    /// name its params comment gives or a default one, which <see cref="MakeNamesValid"/> has to
    /// make usable in code.
    /// </summary>
    private static List<Parameter> NamedParameters(
        LanguageEntry entry,
        List<Diagnostic> diagnostics
    )
    {
        var indices = new HashSet<int>();
        var labels = new List<string>();
        foreach (Match match in Placeholder.Matches(entry.Value))
        {
            var head = match.Groups[1].Value;
            if (head.All(char.IsDigit))
            {
                if (int.TryParse(head, out var index))
                {
                    indices.Add(index);
                }
            }
            else if (!labels.Contains(head))
            {
                labels.Add(head);
            }
        }

        var slotCount = indices.Count == 0 ? 0 : indices.Max() + 1;
        var parameters = new List<Parameter>();
        var nextLabel = 0;
        for (var i = 0; i < slotCount; i++)
        {
            if (!indices.Contains(i) && nextLabel < labels.Count)
            {
                var label = labels[nextLabel++];
                parameters.Add(
                    new Parameter(label.ToLowerInvariant(), label) { Placeholder = label }
                );
            }
            else
            {
                parameters.Add(
                    new Parameter($"param{i + 1}", null)
                    {
                        Placeholder = i.ToString(CultureInfo.InvariantCulture),
                    }
                );
            }
        }
        for (; nextLabel < labels.Count; nextLabel++)
        {
            var label = labels[nextLabel];
            parameters.Add(new Parameter(label.ToLowerInvariant(), label) { Placeholder = label });
        }

        var given = new HashSet<string>(StringComparer.Ordinal);
        foreach (var pair in entry.ParameterNames)
        {
            var placeholder = CanonicalPlaceholder(pair.Key);
            var parameter = parameters.FirstOrDefault(p =>
                string.Equals(p.Placeholder, placeholder, StringComparison.Ordinal)
            );
            if (parameter == null)
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.UnknownPlaceholder,
                        entry.Location,
                        entry.Key,
                        pair.Key
                    )
                );
                continue;
            }
            var name = pair.Value.TrimStart('@');
            if (!given.Add(name))
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.DuplicateParameterName,
                        entry.Location,
                        entry.Key,
                        name
                    )
                );
                continue;
            }
            parameter.Name = parameter.GivenName = name;
        }
        return parameters;
    }

    /// <summary>
    /// Makes the names differ from each other and from <paramref name="reserved"/>, and escapes
    /// keywords. Defaults can clash with a given name (a param named 'param2', say).
    /// </summary>
    private static void MakeNamesValid(List<Parameter> parameters, IEnumerable<string> reserved)
    {
        var taken = new HashSet<string>(reserved, StringComparer.Ordinal);
        foreach (var parameter in parameters)
        {
            var name = Unique(parameter.Name, taken);
            parameter.Name = IsKeyword(name) ? "@" + name : name;
        }
    }

    /// <summary>The index of a numeric placeholder without leading zeros; a name as it is.</summary>
    private static string CanonicalPlaceholder(string placeholder) =>
        placeholder.All(char.IsDigit) && int.TryParse(placeholder, out var index)
            ? index.ToString(CultureInfo.InvariantCulture)
            : placeholder;

    private static void Summary(StringBuilder sb, int indent, string text)
    {
        Line(sb, indent, "/// <summary>");
        foreach (var line in text.Replace("\r\n", "\n").Split('\n'))
        {
            Line(sb, indent, "/// " + EscapeXml(line));
        }
        Line(sb, indent, "/// </summary>");
    }

    private static string EscapeXml(string text) =>
        text.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;");

    private static void Line(StringBuilder sb, int indent, string text)
    {
        sb.Append(' ', indent * 4);
        sb.AppendLine(text);
    }
}
