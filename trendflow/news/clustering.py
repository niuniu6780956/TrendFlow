"""Semantic extension protocols. V0.4.2 CPU backends are in embedding_backends.

E5 candidates remain unverified topic relations, never identical-fact claims.
BGE-M3 is reserved and never auto-downloaded on this hardware.
"""
from typing import Protocol


class EmbeddingProvider(Protocol):
    async def embed(self,texts:list[str])->list[list[float]]:...


class SemanticClusterer(Protocol):
    async def candidate_pairs(self,article_ids:list[str],vectors:list[list[float]])->list[tuple[str,str,float]]:...
