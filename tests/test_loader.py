import unittest

from django_ilangs.loader import translate_template


class LoaderTests(unittest.TestCase):
    def test_translate_template(self):
        html = """
        <html>
        <head><title>Accueil</title></head>
        <body>
            <h1>Bienvenue</h1>
            <p>Clé non traduite</p>
            <input type="text" placeholder="Rechercher" aria-label="Barre">
            <p translate="no">Bienvenue</p>
            <script>const msg = "Bienvenue";</script>
        </body>
        </html>
        """
        translations = {
            "Accueil": "Home",
            "Bienvenue": "Welcome",
            "Clé non traduite": "",
            "Rechercher": "Search",
            "Barre": "Bar",
        }

        rendered = translate_template(html, translations)

        self.assertIn("<title>Home</title>", rendered)
        self.assertIn("<h1>Welcome</h1>", rendered)
        self.assertIn("<p>Clé non traduite</p>", rendered)
        self.assertIn('placeholder="Search"', rendered)
        self.assertIn('aria-label="Bar"', rendered)
        self.assertIn('<p translate="no">Bienvenue</p>', rendered)
        self.assertIn('<script>const msg = "Bienvenue";</script>', rendered)


if __name__ == "__main__":
    unittest.main()