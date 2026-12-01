"""Local Pygame Android recipe with CPython 3.12-compatible Cython output.

The upstream python-for-android recipe treats Pygame 2.1.0's generated C
files as prebuilt. Those files use CPython internals removed or changed in
3.12. Pygame's own setup.py cython command knows the correct mapping from its
nested .pyx files to the src_c C files, so run that command with the CI-host
Cython 3 before compiling with p4a's target-configured host Python.
"""
import glob
import sys
from pathlib import Path

import sh
from pythonforandroid.logger import shprint
from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.toolchain import current_directory


def patch_mixer_callback(source_path):
    """Mark SDL's C callback as non-throwing for Cython 3's C function type."""
    path = Path(source_path)
    original = path.read_text(encoding="utf-8")
    source = original
    signature = "cdef void recording_cb(void* userdata, Uint8* stream, int len) nogil:"
    safe_signature = (
        "cdef void recording_cb(void* userdata, Uint8* stream, int len) "
        "noexcept nogil:"
    )
    if signature in source:
        source = source.replace(signature, safe_signature, 1)
    elif safe_signature not in source:
        raise RuntimeError("Pygame SDL2 mixer callback signature was not recognized.")

    raising_handler = (
        "        except:\n"
        "            traceback.print_exc()\n"
        "            raise\n"
    )
    safe_handler = (
        "        except:\n"
        "            traceback.print_exc()\n"
    )
    if raising_handler in source:
        source = source.replace(raising_handler, safe_handler, 1)

    if source != original:
        path.write_text(source, encoding="utf-8")
    return source != original


def patch_mixer_callback_type(declaration_path):
    """Match the Cython 3 noexcept function-pointer declaration to recording_cb."""
    path = Path(declaration_path)
    original = path.read_text(encoding="utf-8")
    legacy = (
        "ctypedef void (*mixcallback)(void *udata, Uint8 *stream, int len) "
        "nogil"
    )
    safe = (
        "ctypedef void (*mixcallback)(void *udata, Uint8 *stream, int len) "
        "noexcept nogil"
    )
    if legacy in original:
        updated = original.replace(legacy, safe, 1)
    elif safe in original:
        updated = original
    else:
        raise RuntimeError("Pygame SDL2 mixer callback type declaration was not recognized.")

    if updated != original:
        path.write_text(updated, encoding="utf-8")
    return updated != original


class Pygame2Recipe(CompiledComponentsPythonRecipe):
    version = "2.1.0"
    url = "https://github.com/pygame/pygame/archive/{version}.tar.gz"

    site_packages_name = "pygame"
    name = "pygame"

    depends = [
        "sdl2",
        "sdl2_image",
        "sdl2_mixer",
        "sdl2_ttf",
        "setuptools",
        "jpeg",
        "png",
    ]
    call_hostpython_via_targetpython = False
    install_in_hostpython = False

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            with open(
                "buildconfig/Setup.Android.SDL2.in",
                encoding="utf-8",
            ) as handle:
                setup_template = handle.read()

            env = self.get_recipe_env(arch)
            env["ANDROID_ROOT"] = self.ctx.ndk.sysroot + "/usr"

            png = self.get_recipe("png", self.ctx)
            png_lib_dir = png.get_build_dir(arch.arch) + "/.libs"
            png_inc_dir = png.get_build_dir(arch)

            jpeg = self.get_recipe("jpeg", self.ctx)
            jpeg_inc_dir = jpeg_lib_dir = jpeg.get_build_dir(arch.arch)

            sdl_mixer_includes = ""
            sdl2_mixer_recipe = self.get_recipe("sdl2_mixer", self.ctx)
            for include_dir in sdl2_mixer_recipe.get_include_dirs(arch):
                sdl_mixer_includes += f"-I{include_dir} "

            sdl2_image_includes = ""
            sdl2_image_recipe = self.get_recipe("sdl2_image", self.ctx)
            for include_dir in sdl2_image_recipe.get_include_dirs(arch):
                sdl2_image_includes += f"-I{include_dir} "

            setup_file = setup_template.format(
                sdl_includes=(
                    " -I"
                    + self.ctx.bootstrap.build_dir
                    + "/jni/SDL/include"
                    + " -L"
                    + self.ctx.bootstrap.build_dir
                    + "/libs/"
                    + str(arch)
                    + " -L"
                    + png_lib_dir
                    + " -L"
                    + jpeg_lib_dir
                    + " -L"
                    + arch.ndk_lib_dir_versioned
                ),
                sdl_ttf_includes="-I"
                + self.ctx.bootstrap.build_dir
                + "/jni/SDL2_ttf",
                sdl_image_includes=sdl2_image_includes,
                sdl_mixer_includes=sdl_mixer_includes,
                jpeg_includes="-I" + jpeg_inc_dir,
                png_includes="-I" + png_inc_dir,
                freetype_includes="",
            )
            with open("Setup", "w", encoding="utf-8") as handle:
                handle.write(setup_file)

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        env["USE_SDL2"] = "1"
        env["PYGAME_CROSS_COMPILE"] = "TRUE"
        env["PYGAME_ANDROID"] = "TRUE"
        return env

    def build_compiled_components(self, arch):
        env = self.get_recipe_env(arch)
        cython_env = env.copy()
        if "CYTHONPATH" in cython_env:
            cython_env["PYTHONPATH"] = cython_env["CYTHONPATH"]
        else:
            cython_env.pop("PYTHONPATH", None)
        cython_env.pop("PYTHONNOUSERSITE", None)

        cython_python = sh.Command(sys.executable)
        hostpython = sh.Command(self.hostpython_location)
        with current_directory(self.get_build_dir(arch.arch)):
            mixer_source = Path("src_c/cython/pygame/_sdl2/mixer.pyx")
            if not mixer_source.is_file():
                raise RuntimeError(
                    "Pygame SDL2 mixer source not found; cannot apply Cython 3 callback fix."
                )
            patch_mixer_callback(mixer_source)

            mixer_declarations = Path("src_c/cython/pygame/_sdl2/mixer.pxd")
            if not mixer_declarations.is_file():
                raise RuntimeError(
                    "Pygame SDL2 mixer declarations not found; cannot apply Cython 3 callback type fix."
                )
            patch_mixer_callback_type(mixer_declarations)

            # Pygame's setup.py cython command applies its own source-to-output
            # mapping; the generic p4a CythonRecipe would emit C beside the
            # nested .pyx files instead of into the configured src_c paths.
            shprint(
                cython_python,
                "setup.py",
                "cython",
                "--help",
                _env=cython_env,
            )
            shprint(
                hostpython,
                "setup.py",
                self.build_cmd,
                "-v",
                _env=env,
                *self.setup_extra_args,
            )
            build_dir = glob.glob("build/lib.*")[0]
            shprint(
                sh.find,
                build_dir,
                "-name",
                '"*.o"',
                "-exec",
                env["STRIP"],
                "{}",
                ";",
                _env=env,
            )


recipe = Pygame2Recipe()
