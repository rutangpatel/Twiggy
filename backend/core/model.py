from core.config import setting
from langchain_groq import ChatGroq
from langchain_openrouter import ChatOpenRouter

def get_model():
    primary_model = ChatOpenRouter(
        model = "liquid/lfm-3-1.7b:free",
        api_key = setting.OPENROUTER_API_KEY,
        timeout = 40000,
        max_retries = 1
    )
    secondary_model = ChatOpenRouter(
        model = "nvidia/nemotron-3.5-super-vl:free",
        api_key = setting.OPENROUTER_API_KEY,
        timeout = 40000,
        max_retries = 1
    )
    groq_model = ChatGroq(
        model = "openai/gpt-oss-120b",
        api_key = setting.GROQ_API_KEY,
        reasoning_effort = "low",
        timeout = 30,
        max_retries = 0
    )
    return primary_model.with_fallbacks([secondary_model, groq_model])
