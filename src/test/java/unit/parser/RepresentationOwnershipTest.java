package unit.parser;

import compiler.parser.initializations.leafs.VariableInitialization;
import compiler.parser.metadata.ArrayMetadata;
import compiler.parser.metadata.DefuzzifierMetadata;
import compiler.parser.metadata.EnumeratedMetadata;
import compiler.parser.metadata.FuzzifierMetadata;
import compiler.parser.metadata.StructureMetadata;
import compiler.parser.metadata.TermMetadata;
import compiler.parser.publishers.leafs.single.SingleDeclaration;
import compiler.parser.publishers.nodes.FuzzyBlock;
import compiler.parser.publishers.nodes.StructureBlock;
import compiler.parser.semantics.DeclaredType;
import compiler.parser.semantics.InitializerIsEnumeratedValue;
import compiler.parser.utils.ArrayParsingContext;
import compiler.parser.utils.ParsedInitializer;
import compiler.parser.utils.PathInitializationInfo;
import compiler.repository.DiagnosticsHandler;
import compiler.repository.SymbolTable;
import compiler.repository.builders.Director;
import compiler.repository.builders.LexemeInfoBuilder;
import compiler.repository.enums.Subtype;
import compiler.repository.enums.Type;
import compiler.repository.enums.Use;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class RepresentationOwnershipTest {
    @Test
    void EnumeratedMetadata_OwnsValuesAndDefault() {
        List<String> source = new ArrayList<>(Arrays.asList("A", "B"));
        EnumeratedMetadata metadata = new EnumeratedMetadata(source);
        source.set(0, "C");
        List<String> parameters = metadata.parameters();
        parameters.clear();
        assertNotEquals(parameters, metadata.parameters());
        assertEquals(Arrays.asList("A", "B"), metadata.parameters());
        assertEquals("A", metadata.initialValue().variableValue());
    }

    @Test
    void TermMetadata_ReturnsIndependentPointLists() {
        TermMetadata metadata = new TermMetadata(Arrays.asList("0", "1", "10", "0"));
        List<String> inferiorLimits = metadata.inferiorLimits();
        List<String> superiorLimits = metadata.superiorLimits();
        inferiorLimits.clear();
        superiorLimits.clear();
        assertNotEquals(inferiorLimits, metadata.inferiorLimits());
        assertNotEquals(superiorLimits, metadata.superiorLimits());
        assertEquals(Arrays.asList("0", "10"), metadata.inferiorLimits());
        assertEquals(Arrays.asList("1", "0"), metadata.superiorLimits());
    }

    @Test
    void FuzzyMetadata_OwnsTermNamesAndPreservesAbsentTerms() {
        FuzzyBlock block = new FuzzyBlock();
        block.add(new SingleDeclaration(new SymbolTable()).identifier("LOW"));
        FuzzifierMetadata fuzzifier = new FuzzifierMetadata(block);
        DefuzzifierMetadata defuzzifier = new DefuzzifierMetadata(null, block, Subtype.INT, null);
        List<String> fuzzifierParameters = fuzzifier.parameters();
        List<String> defuzzifierParameters = defuzzifier.parameters();
        assertNotNull(defuzzifierParameters);
        fuzzifierParameters.clear();
        defuzzifierParameters.clear();
        assertNotEquals(fuzzifierParameters, fuzzifier.parameters());
        assertNotEquals(defuzzifierParameters, defuzzifier.parameters());
        assertEquals(Collections.singletonList("LOW"), fuzzifier.parameters());
        assertEquals(Collections.singletonList("LOW"), defuzzifier.parameters());
        assertNull(new DefuzzifierMetadata(null, null, Subtype.INT, null).parameters());
    }

    @Test
    void StructureMetadata_PreservesInitializationTransferButProtectsNames() {
        StructureBlock block = new StructureBlock();
        SingleDeclaration field = new SingleDeclaration(new SymbolTable()).identifier("X");
        field.initialValue(new VariableInitialization("A"));
        block.add(field);
        StructureMetadata metadata = new StructureMetadata(block);
        LexemeInfoBuilder builder = new LexemeInfoBuilder();
        Director.makeWithMetadata(builder, metadata);
        List<String> parameters = metadata.parameters();
        parameters.clear();
        assertNotEquals(parameters, metadata.parameters());
        assertEquals(Collections.singletonList("X"), metadata.parameters());
        assertSame(metadata.initialValue(), builder.initialValue());
    }

    @Test
    void ArrayMetadata_ProtectsBoundsButTransfersInitialization() {
        ArrayMetadata metadata = new ArrayMetadata(new SymbolTable(), Subtype.INT, null,
                Arrays.asList("0", "2"));
        List<String> inferiorLimits = metadata.inferiorLimits();
        List<String> superiorLimits = metadata.superiorLimits();
        inferiorLimits.clear();
        superiorLimits.clear();
        assertNotEquals(inferiorLimits, metadata.inferiorLimits());
        assertNotEquals(superiorLimits, metadata.superiorLimits());
        assertEquals(Collections.singletonList("0"), metadata.inferiorLimits());
        assertEquals(Collections.singletonList("2"), metadata.superiorLimits());
        LexemeInfoBuilder builder = new LexemeInfoBuilder();
        Director.makeWithMetadata(builder, metadata);
        assertSame(metadata.initialValue(), builder.initialValue());
        metadata.initialValue().put("1", new VariableInitialization("B"));
        assertEquals("B", metadata.initialValue().find("1").orElseThrow(AssertionError::new).variableValue());
    }

    @Test
    void ArrayParsingContext_PreservesGrammarAccumulatorIdentity() {
        List<PathInitializationInfo> paths = new ArrayList<>();
        ArrayParsingContext context = new ArrayParsingContext(1, paths);
        context.getPathsInfo().add(new PathInitializationInfo("0", new VariableInitialization("A")));
        assertSame(paths, context.getPathsInfo());
        assertEquals(1, paths.size());
    }

    @Test
    void EnumeratedAnalyzer_UsesSnapshotAndSharedDiagnostics() {
        List<String> values = new ArrayList<>(Collections.singletonList("A"));
        DiagnosticsHandler diagnostics = new DiagnosticsHandler();
        InitializerIsEnumeratedValue analyzer = new InitializerIsEnumeratedValue(values, diagnostics);
        values.set(0, "B");
        assertTrue(analyzer.check(new ParsedInitializer("A", "", "A")));
        assertFalse(analyzer.check(new ParsedInitializer("B", "", "B")));
        assertEquals(1, diagnostics.getDiagnostics().size());
    }

    @Test
    void SemanticAnalyzerAndPublisher_UseLiveSymbolTable() {
        SymbolTable table = new SymbolTable();
        DiagnosticsHandler diagnostics = new DiagnosticsHandler();
        DeclaredType analyzer = new DeclaredType(table, diagnostics);
        assertFalse(analyzer.check("T"));
        SingleDeclaration declaration = new SingleDeclaration(table).identifier("T");
        declaration.type(Type.SIMPLE).use(Use.TYPE);
        declaration.publish();
        assertTrue(analyzer.check("T"));
        assertEquals(1, diagnostics.getDiagnostics().size());
    }

    @Test
    void Builder_PreservesDirectReferenceContract() {
        List<String> values = new ArrayList<>(Collections.singletonList("A"));
        LexemeInfoBuilder builder = new LexemeInfoBuilder();
        builder.inferiorLimits(values).superiorLimits(values).parameters(values);
        assertSame(values, builder.inferiorLimits());
        assertSame(values, builder.superiorLimits());
        assertSame(values, builder.parameters());
        assertSame(values, builder.build().parameters);
        assertNull(new LexemeInfoBuilder().parameters());
    }
}