import unittest

from django_ilangs.parser import extract_texts, is_translatable


class ParserTests(unittest.TestCase):
    def test_is_translatable(self):
        self.assertTrue(is_translatable("Bonjour"))
        self.assertTrue(is_translatable("  Bienvenue sur le site  "))
        self.assertFalse(is_translatable(""))
        self.assertFalse(is_translatable("   "))
        self.assertFalse(is_translatable("12345"))
        self.assertFalse(is_translatable("© 2026"))
        self.assertFalse(is_translatable("Bonjour {{ user.name }}"))
        self.assertFalse(is_translatable("{% if active %}Oui{% endif %}"))

    def test_extract_texts(self):
        html = """
        <!DOCTYPE html>
        <html>
        <head><title>Accueil</title></head>
        <body>
            <h1>Bienvenue</h1>
            <p>Ceci est un test.</p>
            <input type="text" placeholder="Rechercher" aria-label="Barre de recherche">
            <img src="a.png" alt="Logo principal" title="Mon image">
            <p translate="no">Proofiz</p>
            <script>const x = "Ne pas extraire";</script>
            <style>.a { content: "Ignorer"; }</style>
            <code>print("hello")</code>
            <p>Bonjour {{ user.first_name }}</p>
            <span>2026</span>
        </body>
        </html>
        """
        result = extract_texts(html)
        expected = {
            "Accueil",
            "Bienvenue",
            "Ceci est un test.",
            "Rechercher",
            "Barre de recherche",
            "Logo principal",
            "Mon image",
        }
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()