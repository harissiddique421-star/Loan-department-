"""AI provider abstraction. The rest of the assistant talks to `Provider`, never to a vendor SDK,
so the model or vendor can be changed in one place.

Only Gemini is implemented. The API key stays on the server; nothing here is sent to the browser.
"""
from dataclasses import dataclass, field


class ProviderError(Exception):
    """The provider could not answer (network, quota, bad key, blocked content...)."""


class ProviderNotConfigured(ProviderError):
    pass


@dataclass
class Message:
    role: str            # 'user' or 'assistant'
    text: str


@dataclass
class Reply:
    text: str
    model: str
    input_tokens: int = None
    output_tokens: int = None
    raw: dict = field(default_factory=dict)


class Provider:
    name = "base"

    def generate(self, messages, system=None, model=None, max_output_tokens=None, temperature=None):
        raise NotImplementedError

    def stream(self, messages, system=None, model=None, max_output_tokens=None, temperature=None):
        """Yields text pieces as they arrive."""
        raise NotImplementedError

    def embed(self, texts, task="document"):
        """Returns one vector (list of floats) per text. task: 'document' or 'query'."""
        raise NotImplementedError


_TASK = {"document": "RETRIEVAL_DOCUMENT", "query": "RETRIEVAL_QUERY"}


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, settings, client=None):
        if not settings.gemini_api_key and client is None:
            raise ProviderNotConfigured("GEMINI_API_KEY is not set")
        self.s = settings
        if client is None:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=settings.gemini_api_key,
                                  http_options=types.HttpOptions(timeout=settings.request_timeout * 1000))
        self.client = client

    @staticmethod
    def _contents(messages):
        return [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.text}]}
                for m in messages]

    def _config(self, system, max_output_tokens, temperature):
        cfg = {}
        if system:
            cfg["system_instruction"] = system
        if max_output_tokens:
            cfg["max_output_tokens"] = max_output_tokens
        if temperature is not None:
            cfg["temperature"] = temperature
        return cfg or None

    def generate(self, messages, system=None, model=None, max_output_tokens=None, temperature=None):
        model = model or self.s.chat_model
        try:
            r = self.client.models.generate_content(model=model, contents=self._contents(messages),
                                                    config=self._config(system, max_output_tokens, temperature))
        except Exception as e:  # SDK raises several error types; keep the message, hide the key
            raise ProviderError(_clean(e)) from None
        usage = getattr(r, "usage_metadata", None)
        return Reply(text=r.text or "", model=model,
                     input_tokens=getattr(usage, "prompt_token_count", None),
                     output_tokens=getattr(usage, "candidates_token_count", None))

    def stream(self, messages, system=None, model=None, max_output_tokens=None, temperature=None):
        model = model or self.s.chat_model
        try:
            for chunk in self.client.models.generate_content_stream(
                    model=model, contents=self._contents(messages),
                    config=self._config(system, max_output_tokens, temperature)):
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            raise ProviderError(_clean(e)) from None

    def embed(self, texts, task="document"):
        if not texts:
            return []
        try:
            r = self.client.models.embed_content(
                model=self.s.embed_model, contents=list(texts),
                config={"task_type": _TASK[task], "output_dimensionality": self.s.embed_dim})
        except Exception as e:
            raise ProviderError(_clean(e)) from None
        vectors = [list(e.values) for e in r.embeddings]
        if len(vectors) != len(texts) or any(len(v) != self.s.embed_dim for v in vectors):
            raise ProviderError("Embedding response has an unexpected size")
        return vectors


def _clean(e):
    msg = str(e) or e.__class__.__name__
    return msg.replace("key=", "key=***")[:500]


def get_provider(settings):
    if settings.provider != "gemini":
        raise ProviderNotConfigured(f"Unknown provider: {settings.provider}")
    return GeminiProvider(settings)
