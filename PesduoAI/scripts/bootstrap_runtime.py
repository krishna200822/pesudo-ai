"""Acquire and verify the optional Windows runtimes."""

import argparse
import shutil
from hashlib import file_digest
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

REV = "b9e4379657e1450d04d02eec8e345667265b0a00"
MODEL = f"https://huggingface.co/ggml-org/SmolVLM-256M-Instruct-GGUF/resolve/{REV}/"
SECOND_REV = "72e986006ef53e37cdd3f6d4241c90b0f01df376"
SECOND_MODEL = f"https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF/resolve/{SECOND_REV}/"
BLENDER = "blender-4.5.10-windows-x64"
FILES = {
    "blender.zip": (
        f"https://download.blender.org/release/Blender4.5/{BLENDER}.zip",
        "ef6d846b8015f47ade6df3f9322ce17419080a5d922fa562b6c966064fe30dce",
    ),
    "llama.zip": (
        "https://github.com/ggml-org/llama.cpp/releases/download/b12870/"
        "llama-b12870-bin-win-cpu-x64.zip",
        "438a0cd2fb300cc5c98ca9297b7be1f28a9325580ba4aed303b26ee3dc7c1332",
    ),
    "smolvlm.gguf": (
        MODEL + "SmolVLM-256M-Instruct-Q8_0.gguf",
        "2a31195d3769c0b0fd0a4906201666108834848db768af11de1d2cef7cd35e65",
    ),
    "mmproj.gguf": (
        MODEL + "mmproj-SmolVLM-256M-Instruct-Q8_0.gguf",
        "7e943f7c53f0382a6fc41b6ee0c2def63ba4fded9ab8ed039cc9e2ab905e0edd",
    ),
    "smolvlm-500m.gguf": (
        SECOND_MODEL + "SmolVLM-500M-Instruct-Q8_0.gguf",
        "9d4612de6a42214499e301494a3ecc2be0abdd9de44e663bda63f1152fad1bf4",
    ),
    "mmproj-500m.gguf": (
        SECOND_MODEL + "mmproj-SmolVLM-500M-Instruct-Q8_0.gguf",
        "d1eb8b6b23979205fdf63703ed10f788131a3f812c7b1f72e0119d5d81295150",
    ),
}


def matches(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as content:
        return file_digest(content, "sha256").hexdigest() == expected


def acquire(root, name):
    url, expected = FILES[name]
    path = root / name
    if matches(path, expected):
        print(f"Verified {name}", flush=True)
        return path
    print(f"Downloading {name}", flush=True)
    staging = root / (name + ".partial")
    with urlopen(url, timeout=45) as response, staging.open("wb") as output:
        shutil.copyfileobj(response, output, length=1024 * 1024)
    if not matches(staging, expected):
        raise RuntimeError(f"Checksum mismatch for {name}")
    staging.replace(path)
    return path


def extract(archive_path, destination, executable):
    if (destination / executable).is_file():
        return
    with ZipFile(archive_path) as archive:
        root = destination.resolve()
        if any(
            not (destination / name).resolve().is_relative_to(root) for name in archive.namelist()
        ):
            raise ValueError("Archive contains an invalid relative path.")
        archive.extractall(destination)
    if not (destination / executable).is_file():
        raise RuntimeError("The verified archive did not contain the expected executable.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--blender", action="store_true")
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--comparison-model", action="store_true")
    args = parser.parse_args()
    root = args.runtime
    root.mkdir(parents=True, exist_ok=True)
    if args.blender:
        extract(acquire(root, "blender.zip"), root / "blender", f"{BLENDER}/blender.exe")
    if args.model or args.comparison_model:
        extract(acquire(root, "llama.zip"), root / "llama", "llama-server.exe")
        for name in ("smolvlm.gguf", "mmproj.gguf"):
            acquire(root, name)
    if args.comparison_model:
        for name in ("smolvlm-500m.gguf", "mmproj-500m.gguf"):
            acquire(root, name)


if __name__ == "__main__":
    main()
