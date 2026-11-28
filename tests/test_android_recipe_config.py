import configparser
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AndroidRecipeConfigTests(unittest.TestCase):
    def test_buildozer_uses_local_pygame_recipe(self):
        config = configparser.ConfigParser(interpolation=None)
        self.assertTrue(config.read(ROOT / "buildozer.spec"))
        app = config["app"]

        self.assertEqual(app["p4a.local_recipes"], "./p4a-recipes")
        self.assertEqual(
            app["requirements"],
            "python3==3.12.16,hostpython3==3.12.16,pygame",
        )

        recipe = (ROOT / "p4a-recipes" / "pygame" / "__init__.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "class Pygame2Recipe(CompiledComponentsPythonRecipe)",
            recipe,
        )
        self.assertIn('"setup.py",\n                "cython",\n                "--help"', recipe)

    def test_android_workflow_installs_cython_three(self):
        workflow = (
            ROOT / ".github" / "workflows" / "purple-haze-android-apk.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("cython==3.0.12", workflow)
        self.assertIn("python -m unittest discover -s tests -v", workflow)


if __name__ == "__main__":
    unittest.main()
