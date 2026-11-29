import pytest
from conftest import fake_java
from xmage_poc.environment import resolve_java
from xmage_poc.transport import GameSession


@pytest.mark.parametrize(
    ("version", "allowed"),
    [
        ("21.0.13.1", True),
        ("21.0.14", True),
        ("25.0.5.1", True),
        ("28", True),
        ("21.0.13", False),  # Java4Shell (CVE-2026-114938)
        ("21.0.9", False),  # sorts after 21.0.13 as a string
        ("25.0.5", False),
        ("26.0.2", False),  # unsupported line, never patched
        ("17.0.21.1", False),  # below the required Java 21
        ("1.8.0_513", False),
    ],
)
def test_resolve_java_refuses_unpatched_versions(
    tmp_path, stub_bridge_runtime, version, allowed
):
    java = fake_java(tmp_path, version)
    if allowed:
        assert resolve_java(java) == java
    else:
        with pytest.raises(RuntimeError, match="known security vulnerabilities"):
            resolve_java(java)


def test_resolve_java_refuses_unreadable_version(stub_bridge_runtime):
    with pytest.raises(RuntimeError, match="Could not read the version"):
        resolve_java("/bin/false")


def test_game_session_refuses_unpatched_java(tmp_path, stub_bridge_runtime):
    # The xmage-poc CLI launches games through GameSession, not resolve_java's callers.
    with pytest.raises(RuntimeError, match="known security vulnerabilities"):
        GameSession(tmp_path / "game", java_bin=fake_java(tmp_path, "21.0.13"))
