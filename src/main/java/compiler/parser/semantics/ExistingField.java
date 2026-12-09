package compiler.parser.semantics;

import edu.umd.cs.findbugs.annotations.SuppressFBWarnings;
import compiler.parser.initializations.Initialization;
import compiler.repository.DiagnosticsHandler;
import compiler.repository.diagnostics.general.SemanticError;

public final class ExistingField implements SemanticAnalyzer<String> {
    private final DiagnosticsHandler diagnostics;
    private final Initialization target;

    @SuppressFBWarnings(
            value = "EI_EXPOSE_REP2",
            justification = "Reports missing fields to the shared diagnostic sink."
    )
    public ExistingField(DiagnosticsHandler diagnostics, Initialization target) {
        this.diagnostics = diagnostics;
        this.target = target;
    }

    @Override
    public boolean check(String path) {
        if (target.find(path).isPresent()) {
            return true;
        }
        diagnostics.add(new SemanticError("unknown field " + path));
        return false;
    }
}
