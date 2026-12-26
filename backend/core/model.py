from core.config import setting
from langchain_openrouter import ChatOpenRouter
from langchain_groq import ChatGroq

def get_model():
    # primary = ChatOpenRouter(
    #     model = "google/gemma-4-26b-a4b-it:free",
    #     api_key = setting.OPENROUTER_API_KEY,
    #     max_retries = 0,
    #     timeout = 15000
    # )
    # secondary = ChatOpenRouter(
    #     model = "google/gemma-4-31b-it:free",
    #     api_key = setting.OPENROUTER_API_KEY,
    #     max_retries = 0,
    #     timeout = 20000
    # )
    # tertiary = ChatOpenRouter(
    #     model = "openrouter/free",
    #     api_key = setting.OPENROUTER_API_KEY,
    #     max_retries = 0,
    #     timeout = 20000
    # )
    # return primary.with_fallbacks([secondary, tertiary])
    return ChatGroq(
        model = "openai/gpt-oss-120b",
        api_key = setting.GROQ_API_KEY,
        reasoning_effort = "low",
        timeout = 30,
        max_retries = 1
    )
