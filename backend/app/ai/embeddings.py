"""Embedding providers.

`local` is a deterministic feature-hashing embedder (unigrams + bigrams + character trigrams, signed hashing,
sublinear TF, L2-normalised). It needs no network or API key, which keeps demonstration mode self-contained and
lets pgvector cosine search work identically in every environment. `openai` uses any OpenAI-compatible
embeddings endpoint (OpenAI or Azure OpenAI) and is truncated/padded to the configured dimension.
"""
import hashlib, math
import httpx
from ..core.config import get_settings
from .text import tokens, content_bigrams, CONCEPTS


def _h(feature: str) -> tuple[int, float]:
    d = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    v = int.from_bytes(d, "little")
    return v, (1.0 if (v >> 63) & 1 else -1.0)


def local_embed(text: str, dim: int | None = None) -> list[float]:
    dim = dim or get_settings().embedding_dim
    vec = [0.0] * dim
    toks = tokens(text)
    feats: dict[str, float] = {}
    for t in toks:
        feats[t] = feats.get(t, 0) + 1.0
    for b in content_bigrams(toks):
        feats["b:" + b] = feats.get("b:" + b, 0) + 0.8
    for t in toks:
        if t in CONCEPTS:
            feats["k:" + CONCEPTS[t]] = feats.get("k:" + CONCEPTS[t], 0) + 1.6
    for t in toks:
        if len(t) >= 5:
            for i in range(len(t) - 2):
                g = "c:" + t[i:i + 3]
                feats[g] = feats.get(g, 0) + 0.15
    for f, w in feats.items():
        h, sign = _h(f)
        vec[h % dim] += sign * (1 + math.log(w)) if w >= 1 else sign * w
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def embed_texts(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if s.embedding_provider == "openai" and s.llm_api_key:
        base = (s.llm_base_url or "https://api.openai.com/v1").rstrip("/")
        r = httpx.post(f"{base}/embeddings", headers={"Authorization": f"Bearer {s.llm_api_key}"},
                       json={"model": s.embedding_model, "input": texts, "dimensions": s.embedding_dim}, timeout=60)
        r.raise_for_status()
        out = []
        for item in r.json()["data"]:
            v = item["embedding"][: s.embedding_dim]
            v += [0.0] * (s.embedding_dim - len(v))
            out.append(v)
        return out
    return [local_embed(t) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))
