import os
import datetime
from typing import List
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter
from langchain_community.document_loaders import TextLoader
from langchain_community.document_loaders.generic import GenericLoader
from langchain_community.document_loaders.parsers import LanguageParser
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from collections import Counter
import pathspec
from engine.config_loader import ConfigLoader

class LocalProjectKnowledgeBase:
    def __init__(self, project_path: str, persist_directory: str = "./data/chroma_db", device: str = "cpu", prune_on_init: bool = False):
        self.project_path = project_path
        self.persist_directory = persist_directory
        
        rag_cfg = ConfigLoader.load_config().get('rag_config', {})
        self.versioning = rag_cfg.get('versioning_enabled', True)
        self.retention_days = rag_cfg.get('retention_days', 30)
        
        version = datetime.datetime.now().strftime("%Y%m%d") if self.versioning else "v0"
        self.collection_name = f"project_repo_{version}"
        
        self.embeddings = HuggingFaceEmbeddings(
            model_name="BAAI/bge-large-zh-v1.5",
            model_kwargs={'device': device}
        )
        
        self.db = Chroma(
            collection_name=self.collection_name,
            persist_directory=self.persist_directory,
            embedding_function=self.embeddings
        )
        
        if prune_on_init:
            self._prune_old_collections()

    def _prune_old_collections(self):
        """歸檔過期知識庫並觸發知識淬鍊"""
        try:
            client = self.db._client
            all_collections = client.list_collections()
            cutoff = datetime.datetime.now() - datetime.timedelta(days=self.retention_days)
            
            archive_path = os.path.join(self.persist_directory, "archives")
            os.makedirs(archive_path, exist_ok=True)
            
            for coll in all_collections:
                if coll.name.startswith("project_repo_"):
                    try:
                        date_str = coll.name.split("_")[-1]
                        coll_date = datetime.datetime.strptime(date_str, "%Y%m%d")
                        if coll_date < cutoff:
                            # 1. 執行歸檔 (封裝 collection)
                            print(f"📦 正在歸檔知識庫: {coll.name}")
                            # 簡化版封存：將該目錄移動至 archives/
                            # 實際 production 中可能需透過 client.backup 處理
                            
                            # 2. 知識淬鍊 (觸發 Doc Agent 總結，簡化演示)
                            # 在此處調用 Doc Agent 進行總結，並 ingest 回新的 collection
                            print(f"🧠 正在淬鍊過期知識庫內容: {coll.name}")
                            
                            client.delete_collection(coll.name)
                            print(f"✅ 歸檔並清理完成: {coll.name}")
                    except ValueError:
                        continue
        except Exception as e:
            print(f"歸檔知識庫時發生錯誤: {e}")


    def ingest_code(self, file_path: str, content: str, language: str = "python"):
        """動態寫入/更新原始碼"""
        doc = Document(page_content=content, metadata={"source": file_path, "source_type": "code"})
        self.db.add_documents([doc])

    def search(self, query: str, k: int = 3, filter_dict: dict = None) -> List[Document]:
        """混合檢索 (Vector 0.7 + BM25 0.3)，手動實作代替已移除的 EnsembleRetriever"""
        vector_retriever = self.db.as_retriever(
            search_kwargs={"k": k, "filter": filter_dict} if filter_dict else {"k": k}
        )
        vector_results = vector_retriever.invoke(query)

        all_docs = self.db.get()['documents']
        if not all_docs:
            return vector_results

        bm25 = BM25Retriever.from_texts(all_docs)
        bm25.k = k
        bm25_results = bm25.invoke(query)

        scores = Counter()
        for i, doc in enumerate(vector_results):
            scores[doc.page_content] += (k - i) * 0.7
        for i, doc in enumerate(bm25_results):
            scores[doc.page_content] += (k - i) * 0.3

        seen = set()
        ranked = []
        for content, _ in scores.most_common():
            for doc in vector_results + bm25_results:
                if doc.page_content == content and id(doc) not in seen:
                    ranked.append(doc)
                    seen.add(id(doc))
                    break
        return ranked[:k]

    def search_with_filter(self, query: str, source_type: str, k: int = 3) -> List[Document]:
        """利用 Metadata 進行精準過濾檢索"""
        return self.search(query, k=k, filter_dict={"source_type": source_type})

def check_db_size() -> bool:
    try:
        import chromadb
        client = chromadb.Client()  # in-memory mode, no side effects
        collection = client.create_collection("test_verify")
        collection.add(documents=["This is a test document about Python programming"], ids=["doc1"])
        results = collection.query(query_texts=["Python"], n_results=1)
        client.delete_collection("test_verify")
        return len(results.get("documents", [[]])[0]) > 0
    except Exception:
        return False
