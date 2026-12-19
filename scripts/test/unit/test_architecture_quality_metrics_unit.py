"""Deterministic architecture and JaCoCo complexity counter examples."""
from pathlib import Path
import tempfile
import unittest

from scripts.src.metrics_evidence import COVERAGE_PATH, architecture_metrics, jacoco_cyclomatic_complexity


class ArchitectureQualityMetricsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding='utf-8')
        return path

    def java(self, path, text):
        self.put('src/main/java/' + path, text)

    def test_inventory_and_directed_import_graph(self):
        self.java('compiler/parser/utils/Helper.java', """
package compiler.parser.utils;
import compiler.lexer.Token;
import compiler.lexer.*;
import java.util.List;
import compiler.unknown.Missing;
import compiler.parser.utils.Helper;
import compiler.repository.NoSuchType;
class Helper {
    // import compiler.repository.Store;
    String misleading = "import compiler.repository.Store;";
    class Nested {}
}
interface Handler {}
""")
        self.java('compiler/lexer/Token.java', """
package compiler.lexer;
import static compiler.parser.utils.Helper.*;
enum Token { ONE }
""")
        self.java('compiler/parser/utils/Another.java', """
package compiler.parser.utils;
import compiler.lexer.Token;
import static compiler.lexer.Token.ONE;
class Another {}
""")
        self.java('compiler/repository/Store.java', 'package compiler.repository; class Store {}')
        self.java('compiler/generator/utils/Gen.java', """
package compiler.generator.utils;
import compiler.parser.utils.*;
class Gen {}
""")
        self.java('compiler/FlcCompiler.java', """
package compiler;
import compiler.parser.utils.Helper;
class FlcCompiler {}
""")
        self.java('api/Application.java', """
package api;
import compiler.parser.utils.Helper;
class Application {}
""")
        self.java('compiler/lexer/package-info.java', 'package compiler.lexer;')
        self.put('src/test/java/Test.java', 'import compiler.repository.Store; class Test {}')
        actual = architecture_metrics(self.root)
        self.assertEqual(actual['package_count'], 5)
        self.assertEqual(actual['main_modules'], ['lexer', 'parser', 'generator', 'repository'])
        self.assertEqual(actual['top_level_types_by_kind'],
                         {'class': 5, 'interface': 1, 'enum': 1, 'annotation': 0, 'record': 0})
        self.assertEqual(actual['top_level_type_count'], 7)
        self.assertEqual(actual['class_interface_count'], 6)
        self.assertEqual(actual['java_files'], 6)
        self.assertEqual(actual['non_comment_lines'], sum(row['non_comment_lines'] for row in actual['by_package'].values()))
        self.assertEqual(actual['utils_packages'],
                         ['compiler.generator.utils', 'compiler.parser.utils'])
        utils = actual['by_package']['compiler.parser.utils']
        self.assertEqual(utils['incoming_packages'],
                         ['api', 'compiler', 'compiler.generator.utils', 'compiler.lexer'])
        self.assertEqual(utils['outgoing_packages'], ['compiler.lexer'])
        self.assertEqual((utils['afferent_coupling'], utils['efferent_coupling']), (4, 1))
        self.assertEqual(actual['by_package']['compiler.repository']['afferent_coupling'], 0)
        self.assertEqual(actual['by_package']['compiler.repository']['efferent_coupling'], 0)

    def test_jacoco_weighted_mean_uses_only_package_counters(self):
        self.put(COVERAGE_PATH, """
<report>
  <package name="compiler/lexer">
    <class name="compiler/lexer/A"><counter type="METHOD" missed="0" covered="1"/>
      <counter type="COMPLEXITY" missed="0" covered="4"/></class>
    <counter type="METHOD" missed="1" covered="1"/>
    <counter type="COMPLEXITY" missed="3" covered="5"/>
  </package>
  <package name="compiler/parser/sub">
    <counter type="METHOD" missed="1" covered="2"/>
    <counter type="COMPLEXITY" missed="1" covered="2"/>
  </package>
  <package name="compiler/parser/interfaces"/>
  <package name="api">
    <counter type="METHOD" missed="0" covered="1"/>
    <counter type="COMPLEXITY" missed="0" covered="50"/>
  </package>
  <counter type="COMPLEXITY" missed="4" covered="57"/>
  <counter type="METHOD" missed="2" covered="4"/>
</report>
""")
        result = jacoco_cyclomatic_complexity(self.root)
        self.assertEqual(result['total_complexity'], 11)
        self.assertEqual(result['method_count'], 5)
        self.assertEqual(result['average_per_method'], 2.2)
        self.assertEqual(result['by_module']['lexer']['average_per_method'], 4.0)
        self.assertEqual(result['by_module']['parser']['average_per_method'], 1.0)
        self.assertIsNone(result['by_module']['ast']['average_per_method'])

    def test_complexity_missing_xml_or_incomplete_report_is_unavailable(self):
        self.assertIsNone(jacoco_cyclomatic_complexity(self.root))
        self.put(COVERAGE_PATH, '<report><package name="compiler/lexer">'
                 '<counter type="LINE" missed="1" covered="2"/></package></report>')
        self.assertIsNone(jacoco_cyclomatic_complexity(self.root))

    def test_zero_methods_has_no_average(self):
        self.put(COVERAGE_PATH, '<report><package name="compiler/lexer">'
                 '<counter type="METHOD" missed="0" covered="0"/>'
                 '<counter type="COMPLEXITY" missed="0" covered="0"/></package></report>')
        result = jacoco_cyclomatic_complexity(self.root)
        self.assertEqual(result['method_count'], 0)
        self.assertIsNone(result['average_per_method'])

    def test_malformed_or_inconsistent_counters_are_rejected(self):
        cases = [
            '<counter type="METHOD" missed="1" covered="0"/>',
            '<counter type="METHOD" missed="0" covered="2"/>'
            '<counter type="COMPLEXITY" missed="0" covered="1"/>',
            '<counter type="METHOD" missed="0" covered="1"/>'
            '<counter type="COMPLEXITY" missed="-1" covered="2"/>',
            '<counter type="METHOD" missed="0" covered="1"/>'
            '<counter type="METHOD" missed="0" covered="1"/>'
            '<counter type="COMPLEXITY" missed="0" covered="1"/>',
        ]
        for counters in cases:
            with self.subTest(counters=counters):
                self.put(COVERAGE_PATH, '<report><package name="compiler/lexer">'
                         + counters + '</package></report>')
                with self.assertRaises(ValueError):
                    jacoco_cyclomatic_complexity(self.root)


if __name__ == '__main__':
    unittest.main()
