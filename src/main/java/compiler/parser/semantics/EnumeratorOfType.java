package compiler.parser.semantics;

import edu.umd.cs.findbugs.annotations.SuppressFBWarnings;
import compiler.repository.DiagnosticsHandler;
import compiler.repository.LexemeInfo;
import compiler.repository.SymbolTable;
import compiler.repository.diagnostics.general.SemanticError;
import compiler.repository.enums.Type;

public final class EnumeratorOfType implements SemanticAnalyzer<String> {
    private final SymbolTable symbolTable;
    private final DiagnosticsHandler diagnostics;
    private final String typeName;

    @SuppressFBWarnings(
            value = "EI_EXPOSE_REP2",
            justification = "Checks the live symbol table and reports to the shared diagnostic sink."
    )
    public EnumeratorOfType(SymbolTable symbolTable, DiagnosticsHandler diagnostics, String typeName) {
        this.symbolTable = symbolTable;
        this.diagnostics = diagnostics;
        this.typeName = typeName;
    }

    @Override
    public boolean check(String enumerator) {
        LexemeInfo type = symbolTable.get(typeName);
        if (type != null && type.type == Type.ENUMERATE && type.parameters.contains(enumerator)) {
            return true;
        }
        diagnostics.add(new SemanticError(enumerator + " is not an enumerator of " + typeName));
        return false;
    }
}