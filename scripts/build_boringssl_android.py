"""Build a pinned, symbol-prefixed static BoringSSL archive for AKFC."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path


REVISION = "b75f405cde1cc3c9fb811be155eecabe38f379bb"
REPOSITORY = "https://github.com/google/boringssl.git"


def run(command: list[str], cwd: Path | None = None) -> str:
    return subprocess.run(
        command, cwd=cwd, check=True, text=True, capture_output=True
    ).stdout


def _find_tool(directory: Path, stem: str) -> Path:
    for name in (f"{stem}.exe", stem):
        candidate = directory / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(directory / stem)


def resolve_ndk_tools(ndk_arg: Path | None) -> tuple[Path, Path, Path, Path]:
    raw_ndk = str(ndk_arg) if ndk_arg is not None else os.environ.get("ANDROID_NDK_ROOT", "").strip()
    if not raw_ndk:
        raise ValueError("Specify --ndk <android-ndk-root> or set ANDROID_NDK_ROOT")
    ndk = Path(raw_ndk).resolve()
    prebuilt_root = ndk / "toolchains/llvm/prebuilt"
    if not prebuilt_root.is_dir():
        raise FileNotFoundError(prebuilt_root)
    host_dirs = [p for p in sorted(prebuilt_root.iterdir()) if p.is_dir() and (p / "bin").is_dir()]
    if not host_dirs:
        raise FileNotFoundError(prebuilt_root)
    host_bin = host_dirs[0] / "bin"
    objcopy = _find_tool(host_bin, "llvm-objcopy")
    nm = _find_tool(host_bin, "llvm-nm")
    toolchain = ndk / "build/cmake/android.toolchain.cmake"
    if not toolchain.is_file():
        raise FileNotFoundError(toolchain)
    return ndk, objcopy, nm, toolchain


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, help="Android NDK root (defaults to ANDROID_NDK_ROOT)")
    parser.add_argument("--work", type=Path, help="Working directory for BoringSSL source/build")
    parser.add_argument("--output", type=Path, required=True, help="Output path for libakfc-crypto.a")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    ndk, objcopy, nm, toolchain = resolve_ndk_tools(args.ndk)

    work = (args.work if args.work is not None else args.output.resolve().parent / "boringssl-work").resolve()
    source = work / "boringssl"
    build = work / "build-android-arm64-static"
    if not source.exists():
        work.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--filter=blob:none", "--no-checkout", REPOSITORY, str(source)])
        run(["git", "checkout", REVISION], source)
    if run(["git", "rev-parse", "HEAD"], source).strip() != REVISION:
        raise RuntimeError("BoringSSL checkout is not at the pinned revision")

    ninja = shutil.which("ninja")
    if not ninja:
        candidates = sorted(ndk.parents[1].glob("cmake/*/bin/ninja*"), reverse=True)
        if not candidates:
            raise FileNotFoundError("ninja; install CMake from Android SDK Tools")
        ninja = str(candidates[0])
    run([
        "cmake", "-S", str(source), "-B", str(build), "-G", "Ninja",
        f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_TOOLCHAIN_FILE={toolchain}",
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-24",
        "-DBUILD_SHARED_LIBS=OFF", "-DCMAKE_BUILD_TYPE=Release",
    ])
    run(["cmake", "--build", str(build), "--target", "crypto", "-j", "8"])
    built = build / "crypto/libcrypto.a"
    if not built.is_file():
        built = build / "libcrypto.a"
    if not built.is_file():
        raise FileNotFoundError("BoringSSL static libcrypto.a")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    symbols = {
        line.rsplit(maxsplit=1)[-1]
        for line in run([str(nm), "--defined-only", "--extern-only", str(built)]).splitlines()
        if line.strip() and not line.rstrip().endswith(":")
    }
    mapping = work / "akfc-symbol-map.txt"
    mapping.write_text(
        "".join(f"{name} akfc_{name}\n" for name in sorted(symbols)), encoding="utf-8"
    )
    run([str(objcopy), f"--redefine-syms={mapping}", str(built), str(args.output)])
    print(f"Built symbol-prefixed AKFC crypto archive: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
