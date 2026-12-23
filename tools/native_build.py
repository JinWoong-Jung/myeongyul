"""Build unchanged study physics in a POSIX work copy using CMake and OpenMP."""
import os
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys


def library_suffix(platform=None):
    platform = platform or sys.platform
    if platform == "darwin":
        return ".dylib"
    if platform.startswith("linux"):
        return ".so"
    raise RuntimeError(f"POSIX native build is unsupported on {platform}.")


def mujoco_library(package, platform=None):
    platform = platform or sys.platform
    package = Path(package)
    patterns = {
        "darwin": ("libmujoco*.dylib",),
        "linux": ("libmujoco*.so", "libmujoco*.so.*"),
    }
    keys = [key for key in patterns if platform == key or platform.startswith(key)]
    if not keys:
        raise RuntimeError(f"No MuJoCo shared-library pattern for {platform}.")
    candidates = sorted({p for key in keys for pattern in patterns[key] for p in package.rglob(pattern)
                         if p.is_file()})
    if not candidates:
        raise RuntimeError(f"Could not find libmujoco in the Python package at {package}.")
    return candidates[-1].resolve()


def _replace_required(text, old, new, source_name):
    if old not in text:
        raise RuntimeError(f"Expected platform loader fragment is missing from {source_name}: {old}")
    return text.replace(old, new)


def portable_source(source, output):
    text = Path(source).read_text(encoding="utf-8")
    name = str(source)
    text = _replace_required(
        text,
        "#define NOMINMAX\n#include <windows.h>",
        "#include <dlfcn.h>",
        name,
    )
    text = _replace_required(
        text,
        '#define API extern "C" __declspec(dllexport)',
        '#define API extern "C" __attribute__((visibility("default")))',
        name,
    )
    text = _replace_required(
        text,
        "API int bind_mj(const wchar_t* path) {",
        "API int bind_mj(const char* path) {",
        name,
    )
    text = _replace_required(
        text,
        "auto lib=LoadLibraryW(path); if(!lib)return 0;",
        "auto lib=dlopen(path,RTLD_NOW|RTLD_LOCAL); if(!lib)return 0;",
        name,
    )
    text = _replace_required(
        text,
        "#define GET(var,name) var=reinterpret_cast<decltype(var)>(GetProcAddress(lib,#name)); if(!var)return 0",
        "#define GET(var,name) var=reinterpret_cast<decltype(var)>(dlsym(lib,#name)); if(!var)return 0",
        name,
    )
    Path(output).write_text(text, encoding="utf-8", newline="\n")


def patch_work_copy(target, study, platform=None):
    """Patch only the temporary study copy's loader paths and output suffixes."""
    platform = platform or sys.platform
    suffix = library_suffix(platform)
    if study == "m3":
        paths = [Path(target) / "Source/legacy/runtime.py", Path(target) / "Source/experiment.py",
                 Path(target) / "Source/video_base.py"]
        targets = [paths[0]]
    elif study in ("k210", "focus"):
        paths = [Path(target) / "scripts/engine.py"]
        targets = paths
    else:
        raise ValueError(f"Unknown native study: {study}")

    for path in paths:
        text = original = path.read_text(encoding="utf-8")
        if study == "m3" and path.name == "runtime.py":
            old = " and sys.platform=='win32'"
            if old in text:
                text = text.replace(old, "")
            elif "sys.platform=='win32'" in text:
                raise RuntimeError(f"Unexpected platform check in {path}")
            old_bind = "bind.argtypes=[ct.c_wchar_p];assert bind(str(Path(mj.__file__).parent/'mujoco.dll'))"
            old_posix_bind = "bind.argtypes=[ct.c_wchar_p];assert bind(os.environ['MUJOCO_LIBRARY_PATH'])"
            new_bind = "bind.argtypes=[ct.c_char_p];assert bind(os.environ['MUJOCO_LIBRARY_PATH'].encode())"
            if old_bind in text:
                text = text.replace(old_bind, new_bind)
            elif old_posix_bind in text:
                text = text.replace(old_posix_bind, new_bind)
            elif new_bind not in text:
                raise RuntimeError(f"MuJoCo binding call not found in {path}")
            old_name = "'physics631.dll'"
            new_name = f"'physics631{suffix}'"
            if old_name in text:
                text = text.replace(old_name, new_name)
            elif new_name not in text:
                raise RuntimeError(f"Native library fallback not found in {path}")
        elif path.name == "engine.py":
            text = text.replace("physics63.dll", f"physics63{suffix}")
            text = text.replace("physics631.dll", f"physics631{suffix}")
            old_bind = 'bind.argtypes=[ct.c_wchar_p];assert bind(str(Path(mj.__file__).parent/"mujoco.dll"))'
            old_posix_bind = "bind.argtypes=[ct.c_wchar_p];assert bind(os.environ['MUJOCO_LIBRARY_PATH'])"
            new_bind = "bind.argtypes=[ct.c_char_p];assert bind(os.environ['MUJOCO_LIBRARY_PATH'].encode())"
            if old_bind in text:
                text = text.replace(old_bind, new_bind)
            elif old_posix_bind in text:
                text = text.replace(old_posix_bind, new_bind)
            elif new_bind not in text:
                raise RuntimeError(f"MuJoCo binding call not found in {path}")
        elif path.name == "experiment.py":
            text = text.replace("sensor_plant.dll", f"sensor_plant{suffix}")
        elif path.name == "video_base.py":
            old_font = "@functools.lru_cache(None)\ndef font(size,bold):\n    return ImageFont.truetype('C:/Windows/Fonts/malgun'+('bd' if bold else '')+'.ttf',size)"
            new_font = "@functools.lru_cache(None)\ndef font(size,bold):\n    candidates = ([Path(os.environ['MYEONGYUL_FONT'])] if os.environ.get('MYEONGYUL_FONT') else []) + [Path('/System/Library/Fonts/Supplemental/AppleGothic.ttf'), Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'), Path('/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc'), Path('/usr/share/fonts/truetype/noto/NotoSansKR-Regular.otf'), Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]\n    for candidate in candidates:\n        if candidate.is_file(): return ImageFont.truetype(str(candidate),size)\n    return ImageFont.load_default(size=size)"
            if old_font in text:
                text = text.replace(old_font, new_font)
            elif "C:/Windows/Fonts/malgun" in text:
                raise RuntimeError(f"Unexpected Windows font expression in {path}")
        if text != original:  # rewriting an already patched copy races parallel evaluations
            path.write_text(text, encoding="utf-8", newline="\n")

    for path in targets:
        text = path.read_text(encoding="utf-8")
        if "MUJOCO_LIBRARY_PATH" not in text or "mujoco.dll" in text:
            raise RuntimeError(f"POSIX loader preparation failed for {path}")


def _openmp_root(env):
    candidates = []
    if env.get("CONDA_PREFIX"):
        candidates.append(Path(env["CONDA_PREFIX"]))
    candidates.extend((Path("/opt/homebrew/opt/libomp"), Path("/usr/local/opt/libomp")))
    for root in candidates:
        if (root / "include/omp.h").is_file():
            return root
    return None


def _torch_openmp_runtime(platform):
    spec = importlib.util.find_spec("torch")
    if spec is None or not spec.origin:
        return None
    lib = Path(spec.origin).resolve().parent / "lib"
    patterns = ("libomp.dylib",) if platform == "darwin" else ("libgomp*.so*", "libomp*.so*")
    candidates = sorted({p for pattern in patterns for p in lib.glob(pattern) if p.is_file()})
    return candidates[0].resolve() if candidates else None


def _normalize_darwin_openmp_load_path(output, runtime, env):
    """Conda's libomp can carry a build-prefix install name absent on this Mac."""
    otool = shutil.which("otool", path=env.get("PATH"))
    install_name_tool = shutil.which("install_name_tool", path=env.get("PATH"))
    if not otool or not install_name_tool:
        raise RuntimeError("Xcode Command Line Tools are required to inspect and fix the macOS OpenMP load path.")
    details = subprocess.run([otool, "-L", str(output)], check=True, capture_output=True,
                             text=True, env=env).stdout.splitlines()[1:]
    runtime = str(Path(runtime).resolve())
    for line in details:
        dependency = line.strip().split(" ", 1)[0]
        if Path(dependency).name == Path(runtime).name and dependency != runtime:
            subprocess.run([install_name_tool, "-change", dependency, runtime, str(output)],
                           check=True, env=env)


def build_native(source, output, mujoco_package, env=None, cmake_source=None):
    env = dict(os.environ if env is None else env)
    source, output = Path(source).resolve(), Path(output).resolve()
    if sys.platform not in ("darwin", "linux"):
        raise RuntimeError(f"POSIX native build is unsupported on {sys.platform}.")
    if not source.is_file():
        raise FileNotFoundError(source)
    if shutil.which("cmake", path=env.get("PATH")) is None:
        raise RuntimeError("CMake is missing. Install the platform environment file first.")

    output.parent.mkdir(parents=True, exist_ok=True)
    build_dir = output.parent / f".{output.stem}-cmake"
    build_dir.mkdir(parents=True, exist_ok=True)
    generated = build_dir / "native.cpp"
    portable_source(source, generated)

    package = Path(mujoco_package).resolve()
    include = package / "include"
    if not (include / "mujoco/mujoco.h").is_file():
        raise RuntimeError(f"MuJoCo headers are missing from {include}.")
    cmake_source = Path(cmake_source or Path(__file__).parent / "native").resolve()
    configure = [
        "cmake", "-S", str(cmake_source), "-B", str(build_dir),
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DNATIVE_SOURCE={generated}",
        f"-DMUJOCO_INCLUDE_DIR={include}",
        f"-DNATIVE_NAME={output.stem}",
        f"-DNATIVE_SUFFIX={output.suffix}",
        f"-DOUTPUT_DIR={output.parent}",
    ]
    if sys.platform == "darwin":
        root = _openmp_root(env)
        if root is None:
            raise RuntimeError("OpenMP runtime not found. Install llvm-openmp with environment.yml.")
        runtime = _torch_openmp_runtime(sys.platform)
        if runtime is None:
            raise RuntimeError("PyTorch's OpenMP runtime was not found; install the macOS requirements first.")
        configure += [f"-DOPENMP_INCLUDE_DIR={root / 'include'}",
                      f"-DOPENMP_RUNTIME_LIBRARY={runtime}",
                      f"-DOPENMP_RUNTIME_DIR={runtime.parent}"]
    elif sys.platform.startswith("linux"):
        runtime = _torch_openmp_runtime(sys.platform)
        if runtime is not None:
            configure += [f"-DOPENMP_RUNTIME_LIBRARY={runtime}",
                          f"-DOPENMP_RUNTIME_DIR={runtime.parent}"]
    subprocess.run(configure, check=True, env=env)
    subprocess.run(["cmake", "--build", str(build_dir), "--config", "Release"], check=True, env=env)
    if sys.platform == "darwin":
        _normalize_darwin_openmp_load_path(output, runtime, env)
    if not output.is_file():
        raise RuntimeError(f"CMake did not produce {output}.")
