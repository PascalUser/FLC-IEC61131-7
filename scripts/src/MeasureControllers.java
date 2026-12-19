import compiler.generator.ControllerModel;
import compiler.generator.lowers.ControllerLower;
import compiler.lexer.Lexer;
import compiler.parser.Parser;
import compiler.repository.DiagnosticsHandler;
import compiler.repository.SymbolTable;
import utils.simulation.OutputComparison;
import utils.simulation.QuantizedSimulator;
import utils.simulation.ReferenceSimulator;
import utils.simulation.SimulationComparison;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Locale;

/** Reproduce the exhaustive, eight-bit model comparisons reported in the thesis. */
public final class MeasureControllers {
    private MeasureControllers() { }

    public static void main(String[] args) throws Exception {
        Path examples = Paths.get("src/test/resources/golden/luca");
        boolean slice = args.length == 1 && "--slice".equals(args[0]);
        if (args.length != 0 && !slice) {
            throw new IllegalArgumentException("Expected no arguments or --slice");
        }
        if (!slice) System.out.println("example,output,points,undefined_quantized,undefined_reference,mae,max_error,worst_input");
        for (String name : Arrays.asList("pendulo_invertido", "EstacionamientoCamion", "Autoenfoque")) {
            try (Reader file = Files.newBufferedReader(examples.resolve(name).resolve(name + ".fcl"))) {
                SymbolTable symbols = new SymbolTable();
                DiagnosticsHandler diagnostics = new DiagnosticsHandler();
                Parser parser = new Parser(new Lexer(file, symbols, diagnostics), symbols, diagnostics);
                if (!parser.parse() || diagnostics.hasErrors()) {
                    throw new IllegalStateException(diagnostics.getOutput());
                }
                ControllerModel model = ControllerLower.newInstance(symbols, parser.getAST(), diagnostics)
                        .adapt().orElseThrow(() -> new IllegalStateException(diagnostics.getOutput()));
                if (model.converterRange() != 255 || model.inputs().size() > 3) {
                    throw new IllegalStateException("Unexpected grid for " + name);
                }
                if (slice) {
                    writePendulumSlice(model);
                    return;
                }
                for (OutputComparison row : SimulationComparison.compare(model, 1)) {
                    if (row.worstInputs().length == 0) {
                        throw new IllegalStateException("No comparable samples for " + row.output());
                    }
                    System.out.printf(Locale.ROOT, "%s,%s,%d,%d,%d,%.8f,%.8f,\"%s\"%n",
                            name, row.output(), row.evaluated(), row.undefinedInHardware(),
                            row.undefinedInReference(), row.meanError(), row.maxError(),
                            Arrays.toString(row.worstInputs()));
                }
            }
        }
    }

    private static void writePendulumSlice(ControllerModel model) {
        ReferenceSimulator real = new ReferenceSimulator(model);
        QuantizedSimulator quantized = new QuantizedSimulator(model);
        System.out.println("angle,velocity,reference,quantized");
        for (int angle = 0; angle <= model.converterRange(); angle++) {
            double force = real.evaluate(angle, 226)[0];
            int value = quantized.evaluate(angle, 226)[0].getAsInt();
            System.out.printf(Locale.ROOT, "%d,226,%.8f,%d%n", angle, force, value);
        }
    }
}
