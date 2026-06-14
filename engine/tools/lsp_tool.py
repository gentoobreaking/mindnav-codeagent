import os
import json
import logging
import subprocess
import asyncio
from typing import Optional, List, Dict, Any
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

LSP_SERVERS = {
    "python": ("pyright-langserver", "--stdio"),
    "typescript": ("typescript-language-server", "--stdio"),
    "javascript": ("typescript-language-server", "--stdio"),
}


class LSPClient:
    def __init__(self, language: str):
        self.language = language
        self._process: Optional[subprocess.Popen] = None
        self._request_id = 0
        self._connected = False
        self._capabilities: Dict[str, Any] = {}

    async def connect(self, workspace_root: str) -> bool:
        server_cfg = LSP_SERVERS.get(self.language)
        if not server_cfg:
            logger.warning(f"No LSP server configured for {self.language}")
            return False

        cmd = list(server_cfg)
        try:
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except FileNotFoundError:
            logger.warning(f"LSP server not found: {cmd[0]}")
            return False

        init_result = await self._send_request("initialize", {
            "processId": None,
            "rootUri": f"file://{workspace_root}",
            "capabilities": {},
        })
        if init_result:
            self._capabilities = init_result.get("capabilities", {})
        await self._send_notification("initialized", {})
        self._connected = True
        return True

    async def _send_request(self, method: str, params: dict) -> Optional[dict]:
        if not self._process or not self._process.stdin:
            return None
        self._request_id += 1
        req = json.dumps({
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params,
        }) + "\r\n"
        self._process.stdin.write(req.encode())
        await self._process.stdin.drain()
        return await self._read_response()

    async def _send_notification(self, method: str, params: dict):
        if not self._process or not self._process.stdin:
            return
        req = json.dumps({
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }) + "\r\n"
        self._process.stdin.write(req.encode())
        await self._process.stdin.drain()

    async def _read_response(self) -> Optional[dict]:
        if not self._process or not self._process.stdout:
            return None
        try:
            line = await asyncio.wait_for(self._process.stdout.readline(), timeout=10)
            if not line:
                return None
            text = line.decode().strip()
            if text.startswith("Content-Length"):
                length = int(text.split(":")[1])
                await self._process.stdout.readline()
                body = await asyncio.wait_for(
                    self._process.stdout.readexactly(length), timeout=10
                )
                return json.loads(body.decode())
            return json.loads(text)
        except (asyncio.TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as e:
            logger.debug(f"LSP read error: {e}")
            return None

    async def go_to_definition(self, file_path: str, line: int, col: int) -> str:
        uri = f"file://{file_path}"
        result = await self._send_request("textDocument/definition", {
            "textDocument": {"uri": uri},
            "position": {"line": line, "character": col},
        })
        if not result:
            return "無結果"
        locations = result.get("result", [])
        if isinstance(locations, dict):
            locations = [locations]
        lines = []
        for loc in locations[:10]:
            uri = loc.get("uri", "")
            r = loc.get("range", {})
            start = r.get("start", {})
            lines.append(f"{uri}:{start.get('line', 0)}:{start.get('character', 0)}")
        return "\n".join(lines) if lines else "無結果"

    async def find_references(self, file_path: str, line: int, col: int) -> str:
        uri = f"file://{file_path}"
        result = await self._send_request("textDocument/references", {
            "textDocument": {"uri": uri},
            "position": {"line": line, "character": col},
            "context": {"includeDeclaration": True},
        })
        if not result:
            return "無結果"
        refs = result.get("result", [])
        if isinstance(refs, dict):
            refs = [refs]
        lines = []
        for ref in refs[:20]:
            uri = ref.get("uri", "")
            r = ref.get("range", {})
            start = r.get("start", {})
            lines.append(f"{uri}:{start.get('line', 0)}:{start.get('character', 0)}")
        return "\n".join(lines) if lines else "無結果"

    async def hover(self, file_path: str, line: int, col: int) -> str:
        uri = f"file://{file_path}"
        result = await self._send_request("textDocument/hover", {
            "textDocument": {"uri": uri},
            "position": {"line": line, "character": col},
        })
        if not result:
            return "無資訊"
        hover = result.get("result", {})
        contents = hover.get("contents", {})
        if isinstance(contents, str):
            return contents
        if isinstance(contents, dict):
            return contents.get("value", str(contents))
        if isinstance(contents, list):
            return "\n".join(
                c.get("value", str(c)) if isinstance(c, dict) else str(c)
                for c in contents
            )
        return str(contents)

    async def document_symbols(self, file_path: str) -> str:
        uri = f"file://{file_path}"
        result = await self._send_request("textDocument/documentSymbol", {
            "textDocument": {"uri": uri},
        })
        if not result:
            return "無符號"
        symbols = result.get("result", [])
        if isinstance(symbols, dict):
            symbols = [symbols]
        lines = []
        for s in symbols[:50]:
            name = s.get("name", "?")
            kind = s.get("kind", 0)
            r = s.get("range", s.get("location", {}).get("range", {}))
            start = r.get("start", {}) if isinstance(r, dict) else {}
            lines.append(f"{name} (kind={kind}) at {start.get('line', 0)}:{start.get('character', 0)}")
        return "\n".join(lines) if lines else "無符號"

    async def workspace_symbols(self, query: str) -> str:
        result = await self._send_request("workspace/symbol", {"query": query})
        if not result:
            return "無符號"
        symbols = result.get("result", [])
        if isinstance(symbols, dict):
            symbols = [symbols]
        lines = []
        for s in symbols[:30]:
            name = s.get("name", "?")
            kind = s.get("kind", 0)
            loc = s.get("location", {})
            uri = loc.get("uri", "")
            r = loc.get("range", {})
            start = r.get("start", {})
            lines.append(f"{name} (kind={kind}) at {uri}:{start.get('line', 0)}")
        return "\n".join(lines) if lines else "無符號"

    async def go_to_implementation(self, file_path: str, line: int, col: int) -> str:
        uri = f"file://{file_path}"
        result = await self._send_request("textDocument/implementation", {
            "textDocument": {"uri": uri},
            "position": {"line": line, "character": col},
        })
        if not result:
            return "無結果"
        locations = result.get("result", [])
        if isinstance(locations, dict):
            locations = [locations]
        lines = []
        for loc in locations[:10]:
            uri = loc.get("uri", "")
            r = loc.get("range", {})
            start = r.get("start", {})
            lines.append(f"{uri}:{start.get('line', 0)}")
        return "\n".join(lines) if lines else "無結果"

    async def disconnect(self):
        if self._process:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except asyncio.TimeoutError:
                self._process.kill()
            self._connected = False


_clients: Dict[str, LSPClient] = {}


def _get_client(language: str) -> Optional[LSPClient]:
    if language not in _clients:
        client = LSPClient(language)
        _clients[language] = client
    return _clients[language]


def _is_enabled() -> bool:
    val = os.environ.get("OPENCODE_EXPERIMENTAL_LSP_TOOL", "")
    return val.lower() in ("true", "1", "yes") or os.environ.get("OPENCODE_EXPERIMENTAL", "") in ("true", "1", "yes")


@tool
async def lsp_go_to_definition(file_path: str, line: int, col: int, language: str = "python") -> str:
    """跳轉到符號定義位置。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用（需設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true）"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.go_to_definition(file_path, line, col)


@tool
async def lsp_find_references(file_path: str, line: int, col: int, language: str = "python") -> str:
    """查找符號的所有參考位置。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.find_references(file_path, line, col)


@tool
async def lsp_hover(file_path: str, line: int, col: int, language: str = "python") -> str:
    """顯示符號的懸停資訊（型別、文件等）。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.hover(file_path, line, col)


@tool
async def lsp_document_symbols(file_path: str, language: str = "python") -> str:
    """列出檔案中的所有符號（函式、類別等）。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.document_symbols(file_path)


@tool
async def lsp_workspace_symbols(query: str, language: str = "python") -> str:
    """在工作區中搜尋符號。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.workspace_symbols(query)


@tool
async def lsp_go_to_implementation(file_path: str, line: int, col: int, language: str = "python") -> str:
    """跳轉到符號的實作位置。需要設定 OPENCODE_EXPERIMENTAL_LSP_TOOL=true。"""
    if not _is_enabled():
        return "LSP 工具未啟用"
    client = _get_client(language)
    if not client._connected:
        await client.connect(os.getcwd())
    return await client.go_to_implementation(file_path, line, col)
