import ast
import configparser
import tempfile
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

    def _load_patch_functions(self):
        recipe_path = ROOT / "p4a-recipes" / "pygame" / "__init__.py"
        recipe_source = recipe_path.read_text(encoding="utf-8")
        tree = ast.parse(recipe_source)
        functions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in {"patch_mixer_callback", "patch_mixer_callback_type"}
        ]
        module = ast.Module(body=functions, type_ignores=[])
        namespace = {"Path": Path}
        exec(compile(module, str(recipe_path), "exec"), namespace)
        return recipe_source, namespace

    def test_mixer_callback_patch_is_safe_and_idempotent(self):
        recipe_source, namespace = self._load_patch_functions()
        self.assertLess(
            recipe_source.index("patch_mixer_callback(mixer_source)"),
            recipe_source.index('"setup.py",\n                "cython"'),
        )
        patch = namespace["patch_mixer_callback"]

        with tempfile.TemporaryDirectory() as folder:
            source_path = Path(folder) / "mixer.pyx"
            source_path.write_text(
                "cdef void recording_cb(void* userdata, Uint8* stream, int len) nogil:\n"
                "    with gil:\n"
                "        try:\n"
                "            pass\n"
                "        except:\n"
                "            traceback.print_exc()\n"
                "            raise\n",
                encoding="utf-8",
            )
            self.assertTrue(patch(source_path))
            patched = source_path.read_text(encoding="utf-8")
            self.assertIn(") noexcept nogil:", patched)
            self.assertNotIn("        raise\n", patched)
            self.assertFalse(patch(source_path))

    def test_mixer_callback_type_patch_is_safe_and_idempotent(self):
        recipe_source, namespace = self._load_patch_functions()
        self.assertIn("patch_mixer_callback_type(mixer_declarations)", recipe_source)
        patch = namespace["patch_mixer_callback_type"]

        with tempfile.TemporaryDirectory() as folder:
            declaration_path = Path(folder) / "mixer.pxd"
            declaration_path.write_text(
                "ctypedef void (*mixcallback)(void *udata, Uint8 *stream, int len) nogil\n",
                encoding="utf-8",
            )
            self.assertTrue(patch(declaration_path))
            patched = declaration_path.read_text(encoding="utf-8")
            self.assertIn(") noexcept nogil", patched)
            self.assertFalse(patch(declaration_path))

    def test_android_workflow_installs_cython_three(self):
        workflow = (
            ROOT / ".github" / "workflows" / "purple-haze-android-apk.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("cython==3.0.12", workflow)
        self.assertIn("python -m unittest discover -s tests -v", workflow)


if __name__ == "__main__":
    unittest.main()
