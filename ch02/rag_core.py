"""可重現的知識檢索、候選合併與評估函式。"""
from __future__ import annotations

import hashlib
import os
import json
import math
import re
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent
MODEL_NAME = "BAAI/bge-small-zh-v1.5"
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
DATA = ROOT / "data" / "knowledge.json"
RELATIONS = ROOT / "data" / "relations.json"
INDEX_DIR = ROOT / "index"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def terms(text: str) -> list[str]:
    """以字元二元組保留中文詞片段，並保留英文及數字。"""
    normalized = re.sub(r"\s+", "", text.lower())
    han = re.findall(r"[\u4e00-\u9fff]+", normalized)
    return [part[i:i + 2] for part in han for i in range(len(part) - 1)] + re.findall(r"[a-z0-9]+", normalized)


def corpus_digest(path: Path = DATA) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_model():
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    return SentenceTransformer(MODEL_NAME, device="cpu")


def build_index(model=None, data_path: Path = DATA, output_dir: Path = INDEX_DIR):
    model = model or load_model()
    docs = read_json(data_path)
    if not docs or len({doc["id"] for doc in docs}) != len(docs):
        raise ValueError("知識庫不可為空，且文件 ID 不可重複。")
    vectors = np.asarray(model.encode([d["title"] + "。" + d["text"] for d in docs], normalize_embeddings=True), dtype="float32")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    output_dir.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(output_dir / "knowledge.faiss"))
    (output_dir / "manifest.json").write_text(json.dumps({"model": MODEL_NAME, "corpus_sha256": corpus_digest(data_path), "ids": [d["id"] for d in docs], "dimension": vectors.shape[1]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(docs)


class KnowledgeSearch:
    def __init__(self, model=None, data_path: Path = DATA, output_dir: Path = INDEX_DIR):
        self.docs = read_json(data_path)
        self.relations = read_json(RELATIONS)
        manifest = read_json(output_dir / "manifest.json")
        ids = [d["id"] for d in self.docs]
        if manifest["model"] != MODEL_NAME or manifest["corpus_sha256"] != corpus_digest(data_path) or manifest["ids"] != ids:
            raise ValueError("索引與文件或模型不一致，請重新執行 build。")
        self.index = faiss.read_index(str(output_dir / "knowledge.faiss"))
        if self.index.ntotal != len(ids) or self.index.d != manifest["dimension"]:
            raise ValueError("索引維度或文件數量不一致。")
        self.model = model or load_model()
        self.by_id = {d["id"]: d for d in self.docs}
        self.positions = {d["id"]: i for i, d in enumerate(self.docs)}

    def query_vector(self, query: str):
        return np.asarray(self.model.encode([QUERY_PREFIX + query], normalize_embeddings=True), dtype="float32")[0]

    def vector_search(self, query: str, allowed: set[str], top_k: int = 4):
        if top_k < 1:
            raise ValueError("top_k 必須大於零。")
        vector = self.query_vector(query)
        rows = []
        for i, doc in enumerate(self.docs):
            if doc["access"] in allowed:
                score = float(np.dot(vector, self.index.reconstruct(i)))
                rows.append({"id": doc["id"], "score": score, "routes": ["向量"]})
        return sorted(rows, key=lambda x: (-x["score"], x["id"]))[:top_k]

    def keyword_search(self, query: str, allowed: set[str], top_k: int = 4):
        """小型語料的 BM25 基線；大型語料應改用倒排索引。"""
        from collections import Counter

        docs = [doc for doc in self.docs if doc["access"] in allowed]
        if not docs or top_k < 1:
            return []
        counts = [Counter(terms(doc["title"] + doc["text"])) for doc in docs]
        lengths = [sum(count.values()) for count in counts]
        average = sum(lengths) / len(lengths)
        query_terms = set(terms(query))
        frequencies = {term: sum(term in count for count in counts) for term in query_terms}
        rows = []
        for doc, count, length in zip(docs, counts, lengths):
            score = 0.0
            for term in query_terms:
                frequency = count[term]
                if not frequency:
                    continue
                found_in = frequencies[term]
                idf = math.log(1 + (len(docs) - found_in + 0.5) / (found_in + 0.5))
                score += idf * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / average))
            if score:
                rows.append({"id": doc["id"], "score": score, "routes": ["關鍵字"]})
        return sorted(rows, key=lambda row: (-row["score"], row["id"]))[:top_k]

    def relation_search(self, query: str, allowed: set[str]):
        # 直接從查詢尋找實體，與向量結果互不依賴。
        found = []
        for item in self.relations:
            doc = self.by_id[item["source_id"]]
            if item["entity"] in query and item["relation"][:3] in query and doc["access"] in allowed:
                found.append({"id": doc["id"], "score": None, "routes": ["關係"], "relation": item})
        return found

    def hybrid_search(self, query: str, allowed: set[str], recall_k: int = 4, result_k: int = 3, diversity: float = 0.7):
        if not 0 <= diversity <= 1 or result_k < 1:
            raise ValueError("diversity 須介於 0 與 1，result_k 必須大於零。")
        candidates = {}
        vector_rows = self.vector_search(query, allowed, recall_k)
        relation_rows = self.relation_search(query, allowed)
        for row in vector_rows + relation_rows:
            if row["id"] in candidates:
                candidates[row["id"]]["routes"] = sorted(set(candidates[row["id"]]["routes"] + row["routes"]))
            else:
                candidates[row["id"]] = dict(row)
        q = self.query_vector(query)
        selected = []
        while candidates and len(selected) < result_k:
            scored = []
            for row in candidates.values():
                vec = self.index.reconstruct(self.positions[row["id"]])
                relevance = float(np.dot(q, vec))
                redundancy = max((float(np.dot(vec, self.index.reconstruct(self.positions[old["id"]]))) for old in selected), default=0.0)
                mmr = diversity * relevance - (1 - diversity) * redundancy
                scored.append((mmr, row["id"], relevance))
            mmr, doc_id, relevance = max(scored, key=lambda item: (item[0], item[1]))
            row = candidates.pop(doc_id)
            row.update({"similarity": round(relevance, 4), "mmr_score": round(mmr, 4), "document": self.by_id[doc_id]})
            selected.append(row)
        return selected


def supported_by_evidence(query: str, rows: list[dict]) -> bool:
    if not rows:
        return False
    periods = re.findall(r"第[一二三四]季", query)
    if periods and not any(all(period in row["document"]["title"] + row["document"]["text"] for period in periods) for row in rows):
        return False
    return True


def retrieval_metrics(records: list[dict], ranker) -> dict:
    hits, reciprocal, count = 0, 0.0, 0
    for item in records:
        gold = set(item["relevant"])
        if not gold:
            continue
        count += 1
        ranked = ranker(item["query"])
        hits += len(gold.intersection(ranked[:3])) / len(gold)
        reciprocal += next((1 / i for i, doc_id in enumerate(ranked, 1) if doc_id in gold), 0.0)
    return {"queries": count, "recall_at_3": round(hits / count, 3), "mrr": round(reciprocal / count, 3)}
