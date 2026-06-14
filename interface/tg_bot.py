from __future__ import annotations
import os
import re
import json
import asyncio
import logging
import time
import fnmatch
import redis as redis_lib
from datetime import datetime
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
from engine.graph import build_project_graph
from engine.knowledge_base.local_kb import LocalProjectKnowledgeBase
from engine.core.memory_mgmt import MemoryManager
from engine.project_registry import register_project, list_projects
from engine.skills.skill_tracker import SkillTracker, UserFeedback
from langchain_core.messages import HumanMessage
from langgraph.types import Command
from dotenv import load_dotenv
from watchdog.observers import Observer
from engine.tools.rag_sync import RAGSyncHandler

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

class TelegramInterface:
    def __init__(self):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.allowed_chat_id = os.getenv("TELEGRAM_CHAT_ID")
        self.report_channel_id = os.getenv("TELEGRAM_REPORT_CHANNEL_ID")
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        self.use_distributed = os.getenv("USE_DISTRIBUTED_CODER", "false").lower() == "true"
        if self.use_distributed:
            self.graph = build_project_graph(use_redis=True)
            self.redis_client = redis_lib.Redis.from_url(self.redis_url)
            self.queue_name = "coding_task_queue"
            self.result_channel = "coding_task_result"
        else:
            self.graph = build_project_graph(use_redis=True)
            self.redis_client = None
        self.kbs = {}
        self.memory_manager = MemoryManager()
        self.observers = {}
        
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(
            "🤖 智海編碼協作代理 (MindNav CodeAgent)\n"
            "已整合本地 RAG 與多代理核心。\n\n"
            "🔧 指令列表：\n\n"
            "專案與知識庫：\n"
            "/set_project <路徑> - 設定專案路徑並建立索引\n"
            "/sync_rag - 手動強制同步 RAG 知識庫\n"
            "/projects - 顯示已註冊專案\n\n"
            "對話與記憶：\n"
            "/sessions - 列出近期 sessions\n"
            "/forget - 清除當前對話記憶\n"
            "/memory_stats - 查看記憶狀態\n"
            "/rename <名稱> - 重新命名當前 session\n"
            "/undo - 復原上一個 AI 變更\n\n"
            "模式切換：\n"
            "/plan - 規劃模式（逐步規劃不執行）\n"
            "/build - 建構模式（正常執行）\n\n"
            "任務管理：\n"
            "/tasklist - 列出待辦任務\n"
            "/task - 查看任務清單\n"
            "/interrupt - 中斷當前操作（也可傳送 x）\n\n"
            "回覆指令（回覆 Bot 訊息時使用）：\n"
            "go / 繼續 - 自動執行下個任務\n"
            "開始 Txxx - 執行指定任務\n"
            "狀態 / 進度 - 查看任務統計\n"
            "列表 / 待辦 - 列出待辦任務\n"
        )

    async def cmd_sync_rag(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        if chat_id not in self.kbs:
            await update.message.reply_text("⚠️ 請先使用 /set_project 設定專案目錄")
            return
        await update.message.reply_text("🔄 正在強制同步 RAG 知識庫...")
        try:
            loop = asyncio.get_running_loop()
            kb = self.kbs[chat_id]
            await loop.run_in_executor(None, kb.load_documents)
            await update.message.reply_text("✅ RAG 同步完成")
        except Exception as e:
            await update.message.reply_text(f"❌ 同步失敗: {e}")

    async def cmd_forget(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        if self.memory_manager.forget_thread(thread_id):
            await update.message.reply_text("✅ 已清除當前對話記憶。")
        else:
            await update.message.reply_text("❌ 清除失敗。")

    async def cmd_memory_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        stats = self.memory_manager.get_memory_usage(thread_id)
        await update.message.reply_text(f"🧠 記憶體狀態:\n{stats}")

    async def cmd_interrupt(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        try:
            deleted = False
            if hasattr(self.graph, 'checkpointer') and self.graph.checkpointer:
                try:
                    await self.graph.checkpointer.adelete_thread(thread_id)
                    deleted = True
                except Exception as e:
                    logging.warning(f"adelete_thread failed: {e}")
            self.memory_manager.forget_thread(thread_id)
            await update.message.reply_text("🛑 已中斷當前操作並清除狀態")
        except Exception as e:
            logging.error(f"Interrupt failed: {e}")
            await update.message.reply_text(f"❌ 中斷失敗: {e}")

    async def cmd_plan(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.chat_data["mode"] = "plan"
        await update.message.reply_text(
            "📋 模式切換為 Plan（逐步規劃，不執行）\n"
            "使用 /build 切回正常執行模式"
        )

    async def cmd_build(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.chat_data["mode"] = "build"
        await update.message.reply_text(
            "🔨 模式切換為 Build（正常執行）\n"
            "使用 /plan 切回規劃模式"
        )

    async def cmd_sessions(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        try:
            threads = set()
            if hasattr(self.graph, 'checkpointer') and self.graph.checkpointer:
                config = {"configurable": {}}
                try:
                    async for cp in self.graph.checkpointer.alist(config, limit=50):
                        tid = cp.config["configurable"].get("thread_id", "")
                        if tid:
                            threads.add(tid)
                except Exception as e:
                    logging.warning(f"alist failed: {e}")

            if not threads:
                await update.message.reply_text("📋 目前沒有記錄的 session")
                return

            msg = "📋 近期 Sessions:\n\n"
            for tid in sorted(threads)[:20]:
                msg += f"• {tid}\n"
            msg += f"\n共 {len(threads)} 個 session"
            await update.message.reply_text(msg)
        except Exception as e:
            logging.error(f"Sessions list failed: {e}")
            await update.message.reply_text(f"❌ 查詢失敗: {e}")

    async def cmd_projects(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        try:
            projects = list_projects()
            if not projects:
                await update.message.reply_text("📁 目前沒有註冊的專案")
                return
            msg = "📁 已註冊專案:\n\n"
            for slug, info in projects.items():
                msg += f"• {slug}\n"
                msg += f"  路徑: {info.get('path', '?')}\n"
                msg += f"  建立: {info.get('created', '?')}\n"
                threads = info.get("thread_ids", [])
                if threads:
                    msg += f"  關聯 session: {len(threads)} 個\n"
                msg += "\n"
            await update.message.reply_text(msg)
        except Exception as e:
            await update.message.reply_text(f"❌ 查詢失敗: {e}")

    async def cmd_undo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        config = {"configurable": {"thread_id": thread_id}}
        try:
            if hasattr(self.graph, 'checkpointer') and self.graph.checkpointer:
                current = await self.graph.checkpointer.aget_tuple(config)
                if current and current.parent_config:
                    parent = await self.graph.checkpointer.aget_tuple(current.parent_config)
                    if parent:
                        await self.graph.checkpointer.aput(parent.config, parent.checkpoint, parent.metadata)
                        await update.message.reply_text("↩️ 已復原至上一個狀態")
                        return
            await update.message.reply_text("⚠️ 沒有可復原的狀態")
        except Exception as e:
            await update.message.reply_text(f"❌ 復原失敗: {e}")

    async def cmd_rename(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not context.args:
            await update.message.reply_text("請提供新名稱，例如: /rename my-session")
            return
        new_name = " ".join(context.args)
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        context.chat_data["session_name"] = new_name
        sessions_path = Path("data/session_names.json")
        sessions = {}
        if sessions_path.exists():
            with open(sessions_path) as f:
                sessions = json.load(f)
        sessions[thread_id] = new_name
        with open(sessions_path, "w") as f:
            json.dump(sessions, f, ensure_ascii=False, indent=2)
        await update.message.reply_text(f"✏️ Session 已重新命名為: {new_name}")

    async def cmd_task(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await self._cmd_task_list(update)

    async def set_project(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not context.args:
            await update.message.reply_text("請提供專案路徑，例如: /set_project .")
            return
        
        project_path = context.args[0]
        chat_id = update.effective_chat.id
        
        msg = await update.message.reply_text(f"正在掃描專案並建立索引: {project_path} ...")
        
        try:
            # 非阻塞初始化
            loop = asyncio.get_running_loop()
            kb = LocalProjectKnowledgeBase(project_path=project_path, persist_directory=f"./data/chroma_db_{chat_id}")
            await loop.run_in_executor(None, kb.load_documents)
            
            # 啟動檔案監控
            observer = Observer()
            handler = RAGSyncHandler(kb)
            observer.schedule(handler, project_path, recursive=True)
            observer.start()
            self.observers[chat_id] = observer
            
            self.kbs[chat_id] = kb
            slug = os.path.basename(project_path.rstrip("/"))
            register_project(slug=slug, name=slug, path=project_path, tasks_dir="", thread_id=str(chat_id))
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg.message_id,
                text=f"✅ 專案索引建立完成: {project_path} (已啟用自動監控)"
            )
        except Exception as e:
            logging.error(f"Error in set_project: {e}")
            await update.message.reply_text(f"❌ 建立索引失敗: {e}")

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)
        config = {"configurable": {"thread_id": thread_id}}
        
        # Retrieve final state to get skills_used
        graph_state = self.graph.get_state(config)
        skills_used = graph_state.values.get("skills_used", []) if graph_state else []

        if query.data == "approve":
            await query.edit_message_text(text=f"{query.message.text}\n\n✅ 已確認並存入學習迴路。")
            
            feedback = UserFeedback(
                thread_id=thread_id,
                action="approve",
                related_skills=skills_used
            )
            SkillTracker.record_feedback(feedback)

            if self.report_channel_id:
                try:
                    await context.bot.send_message(
                        chat_id=self.report_channel_id,
                        text=f"📢 **變更已確認**\n來自: {query.message.chat.title or '用戶'}\n內容概要: {query.message.text[:100]}..."
                    )
                except Exception as e:
                    logging.error(f"Failed to send to report channel: {e}")
                    
        elif query.data == "reject":
            await query.edit_message_text(
                text=f"{query.message.text}\n\n❌ 已退回。您可以在下方輸入修改建議或原因（選填）："
            )
            # Store state to capture next message as comment
            context.chat_data["awaiting_feedback_comment"] = {
                "thread_id": thread_id,
                "skills_used": skills_used,
                "timestamp": __import__('datetime').datetime.now().isoformat()
            }
            
            # Record initial rejection immediately
            feedback = UserFeedback(
                thread_id=thread_id,
                action="reject",
                related_skills=skills_used
            )
            SkillTracker.record_feedback(feedback)

    async def _find_task_file(self, task_num: str) -> tuple[str, dict, str] | None:
        tasks_dir = os.path.expanduser("~/Tasks")
        if not os.path.isdir(tasks_dir):
            return None
        for root, dirs, files in os.walk(tasks_dir):
            for f in files:
                if fnmatch.fnmatch(f, f"T{task_num}*.md"):
                    path = os.path.join(root, f)
                    with open(path, encoding="utf-8") as fh:
                        raw = fh.read()
                    front = {}
                    body = raw
                    if raw.startswith("---"):
                        parts = raw.split("---", 2)
                        if len(parts) >= 3:
                            for line in parts[1].strip().splitlines():
                                if ":" in line:
                                    k, v = line.split(":", 1)
                                    front[k.strip()] = v.strip()
                            body = parts[2].strip()
                    return path, front, body
        return None

    async def _cmd_start_task(self, update: Update, task_num: str):
        result = await self._find_task_file(task_num)
        if not result:
            await update.message.reply_text(f"❌ 找不到任務 T{task_num}")
            return

        path, front, body = result
        title = front.get("title", f"T{task_num}")
        status = front.get("status", "unknown")
        if status in ("done", "skip"):
            await update.message.reply_text(f"⚠️ 任務 T{task_num} ({title}) 已是 {status} 狀態，無需執行")
            return

        # 從 body 摘目標段落
        goal = ""
        goal_match = re.search(r"##\s*目標\s*\n(.*?)(?=\n##|\Z)", body, re.DOTALL)
        if goal_match:
            goal = goal_match.group(1).strip()
        accept = ""
        accept_match = re.search(r"##\s*驗收標準\s*\n(.*?)(?=\n##|\Z)", body, re.DOTALL)
        if accept_match:
            accept = accept_match.group(1).strip()

        await update.message.reply_text(f"🚀 開始執行 T{task_num}: {title}")

        query = f"開始執行任務 T{task_num}: {title}"
        if goal:
            query += f"\n\n目標: {goal}"
        if accept:
            query += f"\n\n驗收標準:\n{accept}"

        chat_id = update.effective_chat.id
        config = {"configurable": {"thread_id": str(chat_id)}}
        initial_state = {
            "messages": [HumanMessage(content=query)],
            "tasks": [], "current_code": "", "docs": "",
            "iteration_count": 0, "sender": "user",
            "skills_used": [], "task_results": {},
            "completed_task_ids": [], "pending_dependencies": {},
        }

        try:
            async for event in self.graph.astream(initial_state, config, stream_mode="updates"):
                for node_name, output in event.items():
                    if "messages" in output and output["messages"]:
                        last_msg = output["messages"][-1]
                        content = last_msg.content
                        if content:
                            if len(content) > 4000:
                                content = content[:3997] + "..."
                            await update.message.reply_text(
                                f"🤖 **[{node_name}]**:\n{content}",
                                parse_mode="Markdown",
                            )
            await update.message.reply_text(f"✅ T{task_num} 執行完畢")
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            logging.error(f"Error executing task T{task_num}: {e}\n{tb}")
            await update.message.reply_text(f"❌ T{task_num} 執行失敗: {e}")

    async def _cmd_task_status(self, update: Update):
        tasks_dir = os.path.expanduser("~/Tasks")
        stats = {"done": 0, "in-progress": 0, "pending": 0, "skip": 0}
        projects = {}

        if os.path.isdir(tasks_dir):
            for root, dirs, files in os.walk(tasks_dir):
                for f in files:
                    if fnmatch.fnmatch(f, "T*.md"):
                        path = os.path.join(root, f)
                        with open(path, encoding="utf-8") as fh:
                            raw = fh.read()
                        st = "unknown"
                        if raw.startswith("---"):
                            parts = raw.split("---", 2)
                            if len(parts) >= 3:
                                for line in parts[1].strip().splitlines():
                                    if line.startswith("status:"):
                                        st = line.split(":", 1)[1].strip()
                                        break
                        stats[st] = stats.get(st, 0) + 1
                        proj = Path(path).parent.parent.name
                        projects.setdefault(proj, {"done": 0, "active": 0})
                        if st == "done":
                            projects[proj]["done"] += 1
                        elif st in ("in-progress", "pending"):
                            projects[proj]["active"] += 1

        msg = "📊 **任務狀態總覽**\n\n"
        msg += f"✅ 完成: {stats.get('done', 0)}\n"
        msg += f"🔄 進行中: {stats.get('in-progress', 0)}\n"
        msg += f"⬜ 待辦: {stats.get('pending', 0)}\n"
        msg += f"⏭️ 跳過: {stats.get('skip', 0)}\n\n"
        msg += "**各專案活躍任務:**\n"
        for p, s in sorted(projects.items()):
            if s["active"] > 0 or s["done"] > 0:
                msg += f"- {p}: 🔄{s['active']} ✅{s['done']}\n"
        await update.message.reply_text(msg, parse_mode="Markdown")

    async def _cmd_task_list(self, update: Update):
        tasks_dir = os.path.expanduser("~/Tasks")
        rows = []
        if os.path.isdir(tasks_dir):
            for root, dirs, files in os.walk(tasks_dir):
                for f in sorted(files):
                    if fnmatch.fnmatch(f, "T*.md"):
                        path = os.path.join(root, f)
                        with open(path, encoding="utf-8") as fh:
                            raw = fh.read()
                        front = {}
                        st = "unknown"
                        title = f.replace(".md", "")
                        if raw.startswith("---"):
                            parts = raw.split("---", 2)
                            if len(parts) >= 3:
                                for line in parts[1].strip().splitlines():
                                    if ":" in line:
                                        k, v = line.split(":", 1)
                                        front[k.strip()] = v.strip()
                                st = front.get("status", "unknown")
                                title = front.get("title", title)
                        if st in ("in-progress", "pending"):
                            proj = Path(path).parent.parent.name
                            icon = "🔄" if st == "in-progress" else "⬜"
                            rows.append(f"{icon} {f.replace('.md','')} — {title} ({proj})")

        if not rows:
            await update.message.reply_text("🎉 沒有待辦任務，全部完成了！")
            return

        msg = "**待辦任務列表:**\n\n" + "\n".join(rows)
        await update.message.reply_text(msg, parse_mode="Markdown")

    async def _cmd_go_next(self, update: Update):
        tasks_dir = os.path.expanduser("~/Tasks")
        last_done_project = ""
        last_done_date = ""
        next_task = None

        if not os.path.isdir(tasks_dir):
            await update.message.reply_text("❌ ~/Tasks/ 不存在")
            return

        for root, dirs, files in os.walk(tasks_dir):
            for f in sorted(files):
                if not fnmatch.fnmatch(f, "T*.md"):
                    continue
                path = os.path.join(root, f)
                with open(path, encoding="utf-8") as fh:
                    raw = fh.read()
                if not raw.startswith("---"):
                    continue
                parts = raw.split("---", 2)
                if len(parts) < 3:
                    continue
                front = {}
                for line in parts[1].strip().splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        front[k.strip()] = v.strip()
                if front.get("status", "") == "done":
                    updated = front.get("updated", "")
                    if updated and (not last_done_date or updated > last_done_date):
                        last_done_date = updated
                        last_done_project = Path(path).parent.parent.name

        for root, dirs, files in os.walk(tasks_dir):
            for f in sorted(files):
                if not fnmatch.fnmatch(f, "T*.md"):
                    continue
                path = os.path.join(root, f)
                with open(path, encoding="utf-8") as fh:
                    raw = fh.read()
                front = {}
                if raw.startswith("---"):
                    parts = raw.split("---", 2)
                    if len(parts) >= 3:
                        for line in parts[1].strip().splitlines():
                            if ":" in line:
                                k, v = line.split(":", 1)
                                front[k.strip()] = v.strip()
                if front.get("status", "") == "pending" and Path(path).parent.parent.name == last_done_project:
                    match = re.search(r"T(\d+)", f)
                    if match:
                        next_task = match.group(1)
                        break
            if next_task:
                break

        if not next_task:
            for root, dirs, files in os.walk(tasks_dir):
                for f in sorted(files):
                    if not fnmatch.fnmatch(f, "T*.md"):
                        continue
                    path = os.path.join(root, f)
                    with open(path, encoding="utf-8") as fh:
                        raw = fh.read()
                    front = {}
                    if raw.startswith("---"):
                        parts = raw.split("---", 2)
                        if len(parts) >= 3:
                            for line in parts[1].strip().splitlines():
                                if ":" in line:
                                    k, v = line.split(":", 1)
                                    front[k.strip()] = v.strip()
                    if front.get("status", "") == "pending":
                        match = re.search(r"T(\d+)", f)
                        if match:
                            next_task = match.group(1)
                            break
                if next_task:
                    break

        if not next_task:
            await update.message.reply_text("🎉 沒有待辦任務了！")
            return

        # 根據專案分流：非 mindnav-codeagent → 寫 signal 給 opencode
        if last_done_project and last_done_project != "mindnav-codeagent":
            signal = {
                "task": f"T{next_task}",
                "project": last_done_project,
                "timestamp": time.time(),
            }
            signal_path = os.path.expanduser("~/.opencode_go")
            with open(signal_path, "w") as f:
                json.dump(signal, f)
            await update.message.reply_text(
                f"📋 已通知 opencode 執行 T{next_task}（{last_done_project}）"
            )
            return

        await self._cmd_start_task(update, next_task)

    async def _handle_reply_command(self, update: Update) -> bool:
        reply_msg = update.message.reply_to_message
        if not reply_msg or not reply_msg.from_user or not reply_msg.from_user.is_bot:
            return False

        text = update.message.text.strip() if update.message.text else ""
        if not text:
            return False

        if text.lower() in ("go", "gogo", "go!", "next", "下一個", "繼續"):
            await self._cmd_go_next(update)
            return True

        start_match = re.match(r'^(?:開始|執行|start)\s*T(\d+)', text, re.IGNORECASE)
        if start_match:
            await self._cmd_start_task(update, start_match.group(1))
            return True

        if text in ("狀態", "進度", "查狀態", "status", "進度如何"):
            await self._cmd_task_status(update)
            return True

        if text in ("列表", "有哪些任務", "list", "任務列表", "待辦"):
            await self._cmd_task_list(update)
            return True

        await update.message.reply_text(
            "🤔 不認識的指令，支援：\n"
            "- go — 自動執行下個任務\n"
            "- 開始 Txxx — 執行指定任務\n"
            "- 狀態／進度 — 查看任務完成統計\n"
            "- 列表／待辦 — 列出所有待辦任務"
        )
        return True

    async def _stream_events(self, events, update):
        for node_name, output in events.items():
            if "messages" in output and output["messages"]:
                last_msg = output["messages"][-1]
                content = last_msg.content
                if content:
                    if len(content) > 4000:
                        content = content[:3997] + "..."
                    reply_markup = None
                    if node_name == "PM" and "FINISHED" in content:
                        keyboard = [[
                            InlineKeyboardButton("✅ 確認並報告", callback_data="approve"),
                            InlineKeyboardButton("❌ 退回修改", callback_data="reject"),
                        ]]
                        reply_markup = InlineKeyboardMarkup(keyboard)
                    await update.message.reply_text(
                        f"🤖 **[{node_name}]**:\n{content}",
                        parse_mode="Markdown",
                        reply_markup=reply_markup
                    )

    async def _run_distributed(self, context, update, initial_state, config, status_msg):
        """Run with Coder distributed to worker via Redis queue."""
        chat_id = update.effective_chat.id
        thread_id = str(chat_id)

        async for event in self.graph.astream(initial_state, config, stream_mode="updates"):
            await self._stream_events(event, update)

        state = self.graph.get_state(config)
        if not state or not state.next:
            logging.info(f"Workflow already complete for thread {thread_id}")
            return True

        if "Coder" not in state.next:
            logging.info(f"Coder not in next nodes ({state.next}), workflow may be done or in unexpected state")
            return True

        await update.message.reply_text("🔧 正在將 Coder 任務派發給 Worker...")

        task_payload = json.dumps({"thread_id": thread_id, "timestamp": __import__('time').time()})
        self.redis_client.rpush(self.queue_name, task_payload)
        logging.info(f"已推送 Coder 任務 (Thread: {thread_id})")

        result_received = await self._wait_for_worker_result(thread_id, timeout=120)

        if not result_received:
            await update.message.reply_text("⚠️ Worker 處理超時，請稍後再試")
            return False

        async for event in self.graph.astream(Command(resume=None), config, stream_mode="updates"):
            await self._stream_events(event, update)

        return True

    async def _wait_for_worker_result(self, thread_id: str, timeout: int = 120) -> bool:
        """Wait for worker result via Redis pubsub with timeout."""
        pubsub = self.redis_client.pubsub()
        pubsub.subscribe(self.result_channel)

        try:
            start_time = __import__('time').time()

            while True:
                elapsed = time.time() - start_time
                if elapsed >= timeout:
                    logging.warning(f"Timeout waiting for worker result (Thread: {thread_id})")
                    return False

                message = await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    ),
                    timeout=2.0
                )

                if message:
                    data = json.loads(message.get("data", "{}"))
                    if data.get("thread_id") == thread_id:
                        logging.info(f"收到 Worker 結果 (Thread: {thread_id}): {data}")
                        return True

                await asyncio.sleep(0.1)

        finally:
            pubsub.unsubscribe()
            pubsub.close()

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if self.allowed_chat_id and str(update.effective_chat.id) != self.allowed_chat_id:
            logging.info(f"Message from unauthorized chat: {update.effective_chat.id}")

        user_query = update.message.text
        if not user_query:
            return

        # 回覆指令優先處理 — 回覆 Bot 訊息觸發任務操作
        if await self._handle_reply_command(update):
            return

        # Check if this is a feedback comment
        if "awaiting_feedback_comment" in context.chat_data:
            comment_data = context.chat_data.pop("awaiting_feedback_comment")
            feedback = UserFeedback(
                thread_id=comment_data["thread_id"],
                action="reject",
                comment=user_query,
                related_skills=comment_data["skills_used"]
            )
            SkillTracker.record_feedback(feedback)
            await update.message.reply_text("✅ 已記錄您的回饋建議，這將幫助我們優化技能。")
            return

        chat_id = update.effective_chat.id
        config = {"configurable": {"thread_id": str(chat_id)}}
        initial_state = {
            "messages": [HumanMessage(content=user_query)],
            "tasks": [],
            "current_code": "",
            "docs": "",
            "iteration_count": 0,
            "sender": "user",
            "skills_used": [],
            "task_results": {},
            "completed_task_ids": [],
            "pending_dependencies": {},
        }

        status_msg = await update.message.reply_text("🔍 正在處理您的請求...")

        try:
            if self.use_distributed:
                await self._run_distributed(context, update, initial_state, config, status_msg)
            else:
                async for event in self.graph.astream(initial_state, config, stream_mode="updates"):
                    for node_name, output in event.items():
                        if "messages" in output and output["messages"]:
                            last_msg = output["messages"][-1]
                            content = last_msg.content
                            if content:
                                if len(content) > 4000:
                                    content = content[:3997] + "..."

                                reply_markup = None
                                if node_name == "PM" and "FINISHED" in content:
                                    keyboard = [[
                                        InlineKeyboardButton("✅ 確認並報告", callback_data="approve"),
                                        InlineKeyboardButton("❌ 退回修改", callback_data="reject"),
                                    ]]
                                    reply_markup = InlineKeyboardMarkup(keyboard)

                                await update.message.reply_text(
                                    f"🤖 **[{node_name}]**:\n{content}",
                                    parse_mode="Markdown",
                                    reply_markup=reply_markup
                                )

            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg.message_id,
                text="✅ 任務流程結束"
            )
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            logging.error(f"Error handling message: {e}\n{tb}")
            await update.message.reply_text(f"❌ 發生錯誤: {e}\n{tb[-500:]}" if e else f"❌ 發生錯誤:\n{tb[-500:]}")

    async def startup_notification(self, app):
        try:
            chat_id = self.allowed_chat_id
            if chat_id and "your_telegram" not in str(chat_id):
                await app.bot.send_message(
                    chat_id=chat_id,
                    text="🚀 MindNav CodeAgent 已啟動，可以開始使用了！\n"
                         "傳送任意訊息給我開始協作。"
                )
                logging.info(f"已發送啟動通知至 {chat_id}")
        except Exception as e:
            logging.warning(f"無法發送啟動通知: {e}")

    async def send_report_message(self, text: str):
        if self.report_channel_id and self.token:
            from telegram import Bot
            bot = Bot(self.token)
            try:
                await bot.send_message(chat_id=self.report_channel_id, text=text)
                logging.info(f"Report message sent: {text[:50]}...")
            except Exception as e:
                logging.error(f"Failed to send report message: {e}")

    def run(self):
        if not self.token or "your_telegram_bot_token" in self.token:
            print("TELEGRAM_BOT_TOKEN not set in .env. Bot cannot start.")
            return
            
        app = ApplicationBuilder().token(self.token).post_init(self.startup_notification).build()
        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("set_project", self.set_project))
        app.add_handler(CommandHandler("sync_rag", self.cmd_sync_rag))
        app.add_handler(CommandHandler("forget", self.cmd_forget))
        app.add_handler(CommandHandler("memory_stats", self.cmd_memory_stats))
        app.add_handler(CommandHandler("interrupt", self.cmd_interrupt))
        app.add_handler(CommandHandler("plan", self.cmd_plan))
        app.add_handler(CommandHandler("build", self.cmd_build))
        app.add_handler(CommandHandler("sessions", self.cmd_sessions))
        app.add_handler(CommandHandler("projects", self.cmd_projects))
        app.add_handler(CommandHandler("undo", self.cmd_undo))
        app.add_handler(CommandHandler("rename", self.cmd_rename))
        app.add_handler(CommandHandler("task", self.cmd_task))
        app.add_handler(CommandHandler("tasklist", self.cmd_task))
        app.add_handler(CallbackQueryHandler(self.handle_callback))
        app.add_handler(MessageHandler(filters.Regex(r'^(x|X)$'), self.cmd_interrupt))
        app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), self.handle_message))
        
        print("Telegram Bot is polling with advanced features...")
        app.run_polling()

if __name__ == "__main__":
    bot = TelegramInterface()
    bot.run()
