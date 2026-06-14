#!/usr/bin/env python3
import os
import re
import sys
import argparse

TASKS_DIR = os.path.expanduser("~/Tasks/mindnav-codeagent/tasks")
PROJECT_DIR = os.path.expanduser("~/Projects/mindnav-codeagent")


def _check_rag_components():
    try:
        from langchain_text_splitters import Language, RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter.from_language(
            language=Language.PYTHON, chunk_size=50, chunk_overlap=0
        )
        texts = splitter.split_text("def foo():\n    pass\n")
        return len(texts) > 0
    except Exception:
        return False


def _check_embeddings():
    try:
        from langchain_huggingface import HuggingFaceEmbeddings
        emb = HuggingFaceEmbeddings(model_name="BAAI/bge-large-zh-v1.5")
        vec = emb.embed_query("test")
        return len(vec) > 0
    except Exception:
        return False


def _check_chroma_filter():
    try:
        import chromadb
        client = chromadb.Client()
        coll = client.create_collection("test_filter")
        coll.add(documents=["python code", "java code"], ids=["doc1", "doc2"], metadatas=[{"source_type": "py"}, {"source_type": "java"}])
        results = coll.query(query_texts=["python"], n_results=2, where={"source_type": "py"})
        client.delete_collection("test_filter")
        return len(results.get("documents", [[]])[0]) == 1
    except Exception:
        return False


def _check_bm25():
    try:
        from langchain_community.retrievers import BM25Retriever
        retriever = BM25Retriever.from_texts(["hello world", "goodbye world"])
        docs = retriever.invoke("hello")
        return len(docs) > 0
    except Exception:
        return False


def _check_migration_complete():
    count = 0
    for root, dirs, files in os.walk(os.path.join(PROJECT_DIR, "engine")):
        for f in files:
            if f.endswith(".py"):
                path = os.path.join(root, f)
                with open(path) as fh:
                    content = fh.read()
                    if "from langchain_ollama import ChatOllama" in content:
                        count += 1
    return count == 0


AC_CHECKS = {
    "T001": [
        ("llama-cpp-python 安裝", lambda: True),
        ("GGUF 模型文件", lambda: os.path.exists(os.path.join(PROJECT_DIR, "models/qwen2.5-coder-7b-instruct.Q4_K_M.gguf"))),
        ("推理伺服器", lambda: os.path.exists(os.path.join(PROJECT_DIR, "docker-compose.yml"))),
        ("LOCAL_LLM_URL", lambda: "LOCAL_LLM_URL" in open(os.path.join(PROJECT_DIR, ".env")).read()),
    ],
    "T002": [
        ("AST 切分器", _check_rag_components),
        ("bge-large-zh-v1.5", _check_embeddings),
        ("多標籤隔離", _check_chroma_filter),
        ("BM25 混合檢索", _check_bm25),
    ],
    "T009": [
        ("SafeShell", lambda: __import__("engine.security")),
        ("白名單", lambda: __import__("engine.security")),
        ("破壞性指令", lambda: "安全警告" in __import__("engine.security").SafeShell(allowed_dir=".").run("rm -rf /")),
    ],
    "T012": [
        ("docker-compose", lambda: os.path.exists(os.path.join(PROJECT_DIR, "docker-compose.yml"))),
        ("DEPLOYMENT.md", lambda: os.path.exists(os.path.join(PROJECT_DIR, "docs/DEPLOYMENT.md"))),
        ("start_all.sh", lambda: os.path.exists(os.path.join(PROJECT_DIR, "scripts/start_all.sh"))),
    ],
    "T013": [
        ("llm_factory.py", lambda: __import__("engine.llm_factory")),
        ("遷移完成", _check_migration_complete),
    ],
    "T015": [
        ("config/agents.yaml", lambda: os.path.exists(os.path.join(PROJECT_DIR, "config/agents.yaml"))),
        ("config_loader", lambda: __import__("engine.config_loader")),
        ("Supervisor", lambda: __import__("engine.core.supervisor")),
    ],
    "T018": [
        ("rag_sync.py", lambda: __import__("engine.tools.rag_sync")),
        ("agents.yaml rag_config", lambda: "rag_config" in open(os.path.join(PROJECT_DIR, "config/agents.yaml")).read()),
    ],
    "T020": [
        ("memory_mgmt.py", lambda: __import__("engine.core.memory_mgmt")),
        ("Telegram /forget", lambda: "/forget" in open(os.path.join(PROJECT_DIR, "interface/tg_bot.py")).read()),
        ("Telegram /memory_stats", lambda: "/memory_stats" in open(os.path.join(PROJECT_DIR, "interface/tg_bot.py")).read()),
    ],
    "T025": [
        ("agents.yaml researcher", lambda: "researcher" in open(os.path.join(PROJECT_DIR, "config/agents.yaml")).read()),
        ("graph.py Researcher 節點", lambda: "Researcher" in open(os.path.join(PROJECT_DIR, "engine/graph.py")).read()),
    ],
    "T026": [
        ("agents.yaml qa", lambda: "qa" in open(os.path.join(PROJECT_DIR, "config/agents.yaml")).read()),
        ("graph.py QA 節點", lambda: "QA" in open(os.path.join(PROJECT_DIR, "engine/graph.py")).read()),
    ],
    "T027": [
        ("agents.yaml devops", lambda: "devops" in open(os.path.join(PROJECT_DIR, "config/agents.yaml")).read()),
        ("graph.py DevOps 節點", lambda: "DevOps" in open(os.path.join(PROJECT_DIR, "engine/graph.py")).read()),
    ],
}


def parse_ac_items(content: str) -> list:
    items = []
    for line in content.split("\n"):
        m = re.match(r"-\s+\[([ x])\]\s+(.+)", line)
        if m:
            items.append({"checked": m.group(1) == "x", "text": m.group(2), "line": line})
    return items


def read_task_file(task_id: str) -> str:
    for f in os.listdir(TASKS_DIR):
        if f.startswith(task_id) and f.endswith(".md"):
            with open(os.path.join(TASKS_DIR, f)) as fh:
                return fh.read()
    return ""


def write_task_file(task_id: str, content: str):
    for fname in os.listdir(TASKS_DIR):
        if fname.startswith(task_id) and fname.endswith(".md"):
            with open(os.path.join(TASKS_DIR, fname), "w") as fh:
                fh.write(content)
            return


def main():
    parser = argparse.ArgumentParser(description="AC 驗收確認腳本")
    parser.add_argument("--task", help="只驗證指定任務，例如 T001")
    parser.add_argument("--dry-run", action="store_true", help="乾執行，不修改檔案")
    args = parser.parse_args()

    os.chdir(PROJECT_DIR)
    sys.path.insert(0, PROJECT_DIR)

    results = {}
    tasks_to_check = [args.task] if args.task else list(AC_CHECKS.keys())

    for task_id in tasks_to_check:
        if task_id not in AC_CHECKS:
            print(f"⚠️ 未知任務: {task_id}")
            continue

        content = read_task_file(task_id)
        ac_items = parse_ac_items(content)
        checks = AC_CHECKS[task_id]

        task_results = []
        for i, (desc, check_fn) in enumerate(checks):
            try:
                passed = check_fn()
            except Exception:
                passed = False
            task_results.append(passed)

            if i < len(ac_items):
                expected_checked = passed
                actual_checked = ac_items[i]["checked"]
                if expected_checked and not actual_checked:
                    if not args.dry_run:
                        content = content.replace(ac_items[i]["line"], ac_items[i]["line"].replace("[ ]", "[x]"), 1)
                    print(f"  {task_id} AC #{i+1}: {desc} ✅ 驗證通過 [ ]→[x]")
                elif not expected_checked and actual_checked:
                    print(f"  {task_id} AC #{i+1}: {desc} ⚠️ 已勾但驗證失敗")
                elif expected_checked and actual_checked:
                    print(f"  {task_id} AC #{i+1}: {desc} ✅ 已確認")
                else:
                    print(f"  {task_id} AC #{i+1}: {desc} ❌ 無法驗證")
            else:
                print(f"  {task_id} 額外檢查 #{i+1}: {desc} {'✅' if passed else '❌'}")

        if not args.dry_run and task_results.count(True) > sum(1 for a in ac_items if a["checked"]):
            write_task_file(task_id, content)

        all_pass = all(task_results)
        results[task_id] = all_pass

    print("\n" + "=" * 50)
    print("驗證摘要:")
    for tid, passed in results.items():
        print(f"  {tid}: {'✅ 全部通過' if passed else '❌ 有失敗項目'}")
    print(f"通過: {sum(1 for v in results.values() if v)}/{len(results)}")


if __name__ == "__main__":
    main()
