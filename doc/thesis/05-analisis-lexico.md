# Análisis léxico

Al leer el programa, el analizador sintáctico necesita saber si el siguiente elemento representa un número, una palabra reservada o un nombre. También necesita su contenido para construir las declaraciones y las reglas. La especificación `Lexer.flex` separa el reconocimiento por expresiones regulares de las operaciones que preparan el valor.

Para un literal natural, la regla generada por JFlex llama a `processAndSaveYylval`. El método recibe un transformador y un analizador semántico. El primero prepara el texto y el segundo decide qué información guardar. La siguiente secuencia corresponde a un literal numérico válido.

[Intercambio de categoría y valor durante la lectura de un número](../diagrams/thesis_lexer.mmd){#fig-lexer width=81%}

`yylex()` entrega la categoría y `getLVal()` permite consultar el valor que quedó en `yylval`. La tabla conserva los metadatos del literal. Si vuelve a aparecer la misma clave, `putIfAbsent` permite reutilizar su primera entrada. El esquema muestra la ruta numérica, ya que los separadores y las palabras reservadas pueden resolverse directamente en las reglas léxicas.

## Normalización según la familia

El orden de las transformaciones es significativo. En un natural con separadores y ceros iniciales, `UnderscoreRemover` elimina primero los guiones bajos. Luego `StripLeadingZeros` conserva la parte significativa y deja al menos un dígito si el valor es cero. Así, las grafías que expresan el mismo número pueden compartir una clave. En los literales con base, la transformación específica protege el prefijo que indica cómo interpretar los dígitos.

Los identificadores se convierten a mayúsculas. Esta operación explica por qué el nombre `angulo` del ejemplo se consulta como `ANGULO`. En las cadenas de caracteres se resuelven secuencias hexadecimales y de escape. Aplicar la normalización de identificadores a las cadenas alteraría su contenido. `LexicalPreprocessors` reúne las cadenas de operaciones de cada familia y permite compartir transformaciones sin imponer una secuencia universal.

Los intervalos temporales requieren además reconocer las magnitudes que componen el valor. Se tratan por separado los ceros de una magnitud y las magnitudes completas que pueden omitirse. Para fechas y horas, la configuración puede conservar el texto antes de delegar la validación en el analizador correspondiente.

## Rangos, recuperación y diagnósticos

`NumbersAnalyzer` fija una secuencia común. Primero interpreta el lexema. Si obtiene un subtipo desconocido, agrega el diagnóstico específico y solicita un valor de recuperación. Finalmente construye la información del literal y devuelve el token. Cada familia define cómo interpretar la entrada y qué recuperación admite.

`Naturals` permite observar el límite entre representación y escritura. El número 255 cabe en `USINT`, mientras que 256 necesita `UINT`. Ambos producen la misma categoría sintáctica. La información que los distingue queda en el subtipo de la tabla. Si se excede incluso el máximo de `ULINT`, se registra `NaturalOutOfRange` y se utiliza el máximo representable para continuar el reconocimiento. El valor recuperado debe interpretarse junto con su diagnóstico.

El lexer se verifica por separado en `LexerTokenizationTest` (categorías), `LexerSymbolTableTest` (metadatos) y `LexerDiagnosticHandlerTest` (diagnósticos).
