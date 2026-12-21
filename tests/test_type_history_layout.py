import re
import unittest

from app import app


class TypeHistoryLayoutTests(unittest.TestCase):
    def test_desktop_history_and_result_do_not_use_negative_offsets(self):
        """Negative left margins clip History when Tailwind fills the viewport."""
        html = app.test_client().get('/typeeffectiveness').get_data(as_text=True)
        styles = '\n'.join(re.findall(r'<style>(.*?)</style>', html, re.DOTALL))
        desktop = re.search(r'/\* Desktop hide mobile toggle \*/(.*?)/\* Robust mobile override', styles, re.DOTALL)
        assert desktop is not None
        for selector in ('#history', '#main-result'):
            with self.subTest(selector=selector):
                rule = re.search(re.escape(selector) + r'\s*\{([^}]+)\}', desktop.group(1))
                assert rule is not None
                self.assertNotRegex(rule.group(1), r'margin-left\s*:\s*-')

    def test_dual_cards_keep_a_compact_desktop_gap(self):
        """Two 500px cards should still fit beside History at 1280px."""
        html = app.test_client().get('/typeeffectiveness').get_data(as_text=True)
        styles = '\n'.join(re.findall(r'<style>(.*?)</style>', html, re.DOTALL))
        desktop = re.search(r'/\* Desktop hide mobile toggle \*/(.*?)/\* Robust mobile override', styles, re.DOTALL)
        assert desktop is not None
        result = re.search(r'#main-result\s*\{([^}]+)\}', desktop.group(1))
        assert result is not None
        self.assertRegex(result.group(1), r'gap\s*:\s*(?:0\.75rem|12px)')


if __name__ == '__main__':
    unittest.main()
