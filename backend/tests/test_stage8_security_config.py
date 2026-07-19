from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v60_defaults_to_anythingllm() -> None:
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "KNOWLEDGE_PROVIDER=anythingllm" in env_example
    assert "KNOWLEDGE_API_KEY=" in env_example
    assert "KNOWLEDGE_PROVIDER=${KNOWLEDGE_PROVIDER:-anythingllm}" in compose
    assert 'profiles: ["ragwebui"]' in compose
