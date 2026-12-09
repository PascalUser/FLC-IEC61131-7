package compiler.parser.metadata;

import edu.umd.cs.findbugs.annotations.SuppressFBWarnings;
import compiler.parser.facades.DimensionCalculator;
import compiler.parser.facades.RangesParser;
import compiler.parser.initializations.Factory;
import compiler.parser.initializations.Initialization;
import compiler.parser.initializations.nodes.RepeatedInitialization;
import compiler.repository.SymbolTable;
import compiler.repository.builders.LexemeInfoView;
import compiler.repository.enums.Source;
import compiler.repository.enums.Subtype;
import compiler.repository.enums.Type;
import compiler.repository.enums.Use;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/**
 * Metadata of an array type: element subtype and dimension ranges.
 *
 * @author Matias Ortiz
 * @author Victoriano Etcheverria
 * @version 1.0-SNAPSHOT
 * @since 1.0-SNAPSHOT
 */
public final class ArrayMetadata implements LexemeInfoView {
    private final Subtype subtype;
    private final String customType;
    private final List<String> inferiorLimits;
    private final List<String> superiorLimits;
    private final RepeatedInitialization initialValue;

    /**
     * Creates the metadata of an array type.
     *
     * @param symbolTable symbol table of the program
     * @param subtype subtype of the array elements
     * @param customType custom type name of the elements, or {@code null} for primitive elements
     * @param ranges dimension ranges as written in the source
     */
    public ArrayMetadata(SymbolTable symbolTable, Subtype subtype, String customType, List<String> ranges) {
        this.subtype = subtype;
        this.customType = customType;

        Initialization defaultValue = (subtype.equals(Subtype.CUSTOM))
                ? (Initialization) Objects.requireNonNull(symbolTable.get(customType)).initialValue
                : Factory.createPrimitiveInitialization(symbolTable, subtype);

        inferiorLimits = new ArrayList<>();
        superiorLimits = new ArrayList<>();
        RangesParser.parse(ranges, inferiorLimits, superiorLimits);

        int dimension = DimensionCalculator.calculate(inferiorLimits, superiorLimits);
        initialValue = new RepeatedInitialization(dimension, defaultValue);
    }


    /** {@inheritDoc} */
    @Override
    public Type type() {
        return Type.ARRAY;
    }

    /**
     * Returns the subtype of this array: the subtype of its element.
     *
     * @return the subtype of the array element
     */
    public Subtype subtype() {
        return subtype;
    }

    /**
     * Returns the custom type name of the array elements.
     *
     * @return the custom type name, or {@code null} for primitive elements
     */
    public String customType() {
        return customType;
    }

    /** {@inheritDoc} */
    @Override
    public Source source() {
        return Source.UNKNOWN;
    }

    /** {@inheritDoc} */
    @Override
    public Use use() {
        return Use.UNKNOWN;
    }

    /** {@inheritDoc} */
    @Override
    public List<String> inferiorLimits() {
        return new ArrayList<>(inferiorLimits);
    }

    /** {@inheritDoc} */
    @Override
    public List<String> superiorLimits() {
        return new ArrayList<>(superiorLimits);
    }

    /** {@inheritDoc} */
    @Override
    public List<String> parameters() {
        return null;
    }

    /**
     * Returns the initial value of this array.
     *
     * @return the initial value of the array
     */
    @SuppressFBWarnings(
            value = "EI_EXPOSE_REP",
            justification = "Transfers the mutable initialization tree to the declaration builder."
    )
    public RepeatedInitialization initialValue() {
        return initialValue;
    }
}
