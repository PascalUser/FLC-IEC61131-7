package compiler.parser.semantics;

import edu.umd.cs.findbugs.annotations.SuppressFBWarnings;
import compiler.repository.DiagnosticsHandler;
import compiler.repository.SymbolTable;
import compiler.repository.diagnostics.general.SemanticError;
import compiler.repository.enums.Type;

import java.util.Objects;

public final class ConstantAcceptingType implements SemanticAnalyzer<String> {
    private final SymbolTable symbolTable;
    private final DiagnosticsHandler diagnostics;

    @SuppressFBWarnings(
            value = "EI_EXPOSE_REP2",
            justification = "Uses the live symbol table and shared diagnostic sink."
    )
    public ConstantAcceptingType(SymbolTable symbolTable, DiagnosticsHandler diagnostics) {
        this.symbolTable = symbolTable;
        this.diagnostics = diagnostics;
    }

    @Override
    public boolean check(String typeName) {
        Type kind = Objects.requireNonNull(symbolTable.get(typeName)).type;
        if (kind != Type.ENUMERATE && kind != Type.STRUCT && kind != Type.ARRAY) {
            return true;
        }
        diagnostics.add(new SemanticError("type " + typeName + " cannot be initialized with a constant"));
        return false;
    }
}
