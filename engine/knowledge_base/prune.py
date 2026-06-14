import os
import sys
import datetime
from chromadb import PersistentClient
from engine.config_loader import ConfigLoader


def prune_collections(persist_directory: str = "./data/chroma_db"):
    cfg = ConfigLoader.load_config().get('rag_config', {})
    retention_days = cfg.get('retention_days', 30)
    cutoff = datetime.datetime.now() - datetime.timedelta(days=retention_days)

    if not os.path.isdir(persist_directory):
        print(f"❌ ChromaDB 目錄不存在: {persist_directory}")
        return

    client = PersistentClient(path=persist_directory)
    all_collections = client.list_collections()
    pruned_count = 0

    for coll in all_collections:
        if coll.name.startswith("project_repo_"):
            try:
                date_str = coll.name.split("_")[-1]
                coll_date = datetime.datetime.strptime(date_str, "%Y%m%d")
                if coll_date < cutoff:
                    client.delete_collection(coll.name)
                    print(f"✅ 已清理過期 Collection: {coll.name}")
                    pruned_count += 1
            except ValueError:
                continue

    if pruned_count == 0:
        print("ℹ️ 無過期 Collection 需清理")
    else:
        print(f"📦 共清理 {pruned_count} 個過期 Collection")


if __name__ == "__main__":
    persist = sys.argv[1] if len(sys.argv) > 1 else "./data/chroma_db"
    prune_collections(persist)
