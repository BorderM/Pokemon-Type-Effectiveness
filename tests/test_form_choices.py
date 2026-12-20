import unittest

from app import app, get_form_choices


class FormChoicesTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_urshifu_distinguishes_typing_not_gmax_cosmetics(self):
        choices = get_form_choices('urshifu-single-strike')
        self.assertEqual({f['key'] for f in choices}, {'urshifu-single-strike', 'urshifu-rapid-strike'})
        self.assertEqual({tuple(f['types']) for f in choices}, {('fighting', 'dark'), ('fighting', 'water')})
        self.assertEqual({f['stats']['total'] for f in choices}, {550})

    def test_type_order_alone_is_not_a_battle_difference(self):
        from app import FORM_BY_KEY, FORMS_BY_BASE
        from unittest.mock import patch
        first = {'name': 'sample-a', 'species': 'sample', 'types': ['water', 'fighting'],
                 'stats': {'hp': 1, 'attack': 2, 'defense': 3, 'special_attack': 4, 'special_defense': 5, 'speed': 6, 'total': 21}}
        second = {**first, 'name': 'sample-b', 'types': ['fighting', 'water']}
        with patch.dict(FORM_BY_KEY, {'sample-a': first, 'sample-b': second}), patch.dict(FORMS_BY_BASE, {'sample': ['sample-a', 'sample-b']}):
            self.assertEqual(get_form_choices('sample-a'), [])

    def test_newly_refreshed_form_has_profile_sprite_and_battle_choice(self):
        choices = get_form_choices('chandelure-mega')
        self.assertEqual({form['key'] for form in choices}, {'chandelure', 'chandelure-mega'})
        response = self.client.get('/api/pokemon/profile?name=chandelure-mega')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['key'], 'chandelure-mega')
        self.assertTrue(response.json['abilities'])
        self.assertEqual(self.client.get('/static/sprites/chandelure-mega.png').status_code, 200)

    def test_palafin_distinguishes_stats_even_with_same_types(self):
        choices = get_form_choices('palafin-hero')
        self.assertEqual({f['key'] for f in choices}, {'palafin-zero', 'palafin-hero'})
        self.assertEqual({f['stats']['total'] for f in choices}, {457, 650})

    def test_cosmetic_only_species_has_no_battle_selector(self):
        self.assertEqual(get_form_choices('butterfree-gmax'), [])

    def test_info_route_preserves_exact_form_and_exposes_choices_in_both_contexts(self):
        for path, context in (('/api/pokemon/info', 'types'), ('/api/pokemon/stats', 'stats')):
            with self.subTest(path=path):
                response = self.client.get(path, query_string={'name': 'urshifu-rapid-strike', 'context': context})
                self.assertEqual(response.status_code, 200)
                data = response.json[0]
                self.assertEqual(data['name'], 'urshifu-rapid-strike')
                self.assertEqual(data['profile_key'], 'urshifu-rapid-strike')
                self.assertEqual(data['types'], ['fighting', 'water'])
                self.assertEqual({f['key'] for f in data['battle_forms']}, {'urshifu-single-strike', 'urshifu-rapid-strike'})

    def test_pages_load_shared_accessible_form_selector(self):
        for path in ('/pokemon/urshifu-single-strike', '/stats?name=urshifu-rapid-strike', '/typeeffectiveness?name=urshifu-rapid-strike'):
            with self.subTest(path=path):
                html = self.client.get(path).get_data(as_text=True)
                self.assertIn('/static/formSelector.js', html)
                self.assertIn('form-selector', html)

    def test_gmax_exact_link_retains_presentation_without_claiming_battle_difference(self):
        response = self.client.get('/api/pokemon/info?name=urshifu-rapid-strike-gmax')
        self.assertEqual(response.status_code, 200)
        data = response.json[0]
        self.assertEqual(data['name'], 'urshifu-rapid-strike-gmax')
        self.assertEqual(data['types'], ['fighting', 'water'])
        self.assertEqual(len(data['battle_forms']), 2)
        profile = self.client.get('/api/pokemon/profile?name=urshifu-rapid-strike-gmax').json
        self.assertEqual(profile['key'], 'urshifu-rapid-strike-gmax')
        self.assertEqual(len(profile['battle_forms']), 2)


if __name__ == '__main__':
    unittest.main()
