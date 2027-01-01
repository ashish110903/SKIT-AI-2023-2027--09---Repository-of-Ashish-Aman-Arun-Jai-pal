"""Compiles the real firmware logic for the PC and runs its checks."""

import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def test_firmware_logic_on_host(tmp_path):
    compiler = shutil.which("g++") or shutil.which("clang++")
    if compiler is None:
        pytest.skip("No C++ compiler found")
    program = tmp_path / "host_tests.exe"
    subprocess.run(
        [compiler, "-std=c++17", "-Wall", "-Wextra", "-static", str(HERE / "host_tests.cpp"), "-o", str(program)],
        check=True, timeout=100,
    )
    result = subprocess.run([str(program)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout
