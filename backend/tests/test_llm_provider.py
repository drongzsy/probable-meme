from core.llm_provider import OpenAICompatibleProvider


def test_openai_compatible_provider_normalizes_v1_base_url():
    provider = OpenAICompatibleProvider(base_url="http://llm.example/v1", model="demo", api_key="test")

    assert provider.api_base_url == "http://llm.example/v1"


def test_openai_compatible_provider_adds_missing_v1_base_url():
    provider = OpenAICompatibleProvider(base_url="http://llm.example", model="demo", api_key="test")

    assert provider.api_base_url == "http://llm.example/v1"
