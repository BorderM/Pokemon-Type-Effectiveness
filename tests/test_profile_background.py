import re
import unittest

from app import app


class ProfileBackgroundTests(unittest.TestCase):
    def test_profile_body_covers_viewport_with_distinct_header(self):
        """The short profile page must not expose the browser's canvas color."""
        html = app.test_client().get('/pokemon/ninetales').get_data(as_text=True)
        styles = '\n'.join(re.findall(r'<style>(.*?)</style>', html, re.DOTALL))

        def declaration(pattern, source):
            match = re.search(pattern, source, re.MULTILINE)
            assert match is not None, pattern
            return match.group(1).strip()

        root = declaration(r':root\s*\{([^}]+)\}', styles)
        body = declaration(r'^\s*body\s*\{([^}]+)\}', styles)
        header = declaration(r'\.fixed-header\s*\{([^}]+)\}', styles)

        self.assertRegex(body, r'min-height\s*:\s*100(?:d)?vh')
        page_color = declaration(r'--page-bg:\s*([^;]+)', root)
        header_color = declaration(r'--header-bg:\s*([^;]+)', root)
        self.assertNotEqual(header_color, page_color)
        self.assertIn('background: var(--header-bg)', header)


if __name__ == '__main__':
    unittest.main()
