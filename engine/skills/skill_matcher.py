import logging
from typing import List, Dict, Any
from engine.skills.manager import SkillManager
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

_embeddings_cache = None
_skill_embeddings = {}


def _get_embeddings():
    global _embeddings_cache
    if _embeddings_cache is None:
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
            _embeddings_cache = HuggingFaceEmbeddings(
                model_name="BAAI/bge-large-zh-v1.5",
                model_kwargs={"device": "cpu"}
            )
        except Exception as e:
            logger.warning(f"HuggingFaceEmbeddings unavailable: {e}")
            _embeddings_cache = False
    return _embeddings_cache if _embeddings_cache else None


class SkillMatcher:
    def __init__(self, role: str = "coder"):
        config = ConfigLoader.load_config().get("skill_matching", {})
        self.enabled = config.get("enabled", True)
        self.top_k = config.get("top_k", 3)
        self.method = config.get("method", "keyword")
        self.role = role
        SkillManager._scan_auto_skills()

    def match(self, query: str) -> List[Dict[str, Any]]:
        if not self.enabled or not query:
            return []

        skills = SkillManager.list_auto_skills(role=self.role)
        if not skills:
            return []

        if self.method == "vector":
            return self._vector_match(query, skills)
        else:
            return self._keyword_match(query, skills)

    def _keyword_match(self, query: str, skills) -> List[Dict[str, Any]]:
        results = []
        q = query.lower()
        for skill in skills:
            fp = skill.frontmatter
            score = 0
            pattern = fp.get("trigger_pattern", "")
            for kw in pattern.split(","):
                kw = kw.strip().lower()
                if kw and kw in q:
                    score += 1
            overview = fp.get("overview", "") or skill.body[:200]
            if score > 0 or any(kw in overview.lower() for kw in q.split() if len(kw) > 1):
                score += 1
            if score > 0:
                results.append({
                    "name": skill.name,
                    "score": score,
                    "frontmatter": fp,
                    "body": skill.body,
                })
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:self.top_k]

    def _vector_match(self, query: str, skills) -> List[Dict[str, Any]]:
        embeddings = _get_embeddings()
        if not embeddings:
            return self._keyword_match(query, skills)

        global _skill_embeddings
        for skill in skills:
            if skill.name not in _skill_embeddings:
                try:
                    text = f"{skill.frontmatter.get('trigger_pattern', '')} {skill.body[:1000]}"
                    _skill_embeddings[skill.name] = embeddings.embed_query(text)
                except Exception:
                    _skill_embeddings[skill.name] = None

        try:
            query_vec = embeddings.embed_query(query)
        except Exception as e:
            logger.warning(f"Query embedding failed: {e}")
            return self._keyword_match(query, skills)

        from collections import Counter
        scores = Counter()
        for skill in skills:
            skill_vec = _skill_embeddings.get(skill.name)
            if skill_vec is None:
                continue
            sim = sum(a * b for a, b in zip(query_vec, skill_vec))
            scores[skill.name] = sim

        results = []
        for skill in skills:
            s = scores.get(skill.name, 0)
            if s > 0.3:
                results.append({
                    "name": skill.name,
                    "score": round(s, 3),
                    "frontmatter": skill.frontmatter,
                    "body": skill.body,
                })
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:self.top_k]

    def format_context(self, matched: List[Dict[str, Any]]) -> str:
        if not matched:
            return ""
        lines = ["<skill-context>"]
        lines.append("以下為相關的可重用技能，供參考：")
        lines.append("")
        for i, m in enumerate(matched, 1):
            lines.append(f"[技能 #{i}] {m['name']}")
            if m["body"]:
                body = m["body"]
                if len(body) > 800:
                    body = body[:800] + "..."
                lines.append(body)
            lines.append("")
        lines.append("</skill-context>")
        return "\n".join(lines)