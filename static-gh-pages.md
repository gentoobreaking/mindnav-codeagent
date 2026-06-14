------------------------------
## 🚀 GitHub Pages 部署指南 (gh-pages)
本指南介紹如何使用 gh-pages 套件，將專案中的前端靜態頁面快速部署至 GitHub Pages。
------------------------------
## 🛠️ 步驟 1：專案初始化與安裝套件
首先，在專案根目錄進行 npm 初始化，並安裝 gh-pages 作為開發依賴套件。

# 初始化 npm 專案（若已有 package.json 可跳過）
npm init -y
# 安裝 gh-pages 套件
npm install gh-pages

------------------------------
## 🙈 步驟 2：配置 Git 忽略檔案
建立或編輯 .gitignore 檔案，確保排除 node_modules 避免上傳至 Git 倉庫。

vim .gitignore

.gitignore 檔案內容：

node_modules/

------------------------------
## ⚙️ 步驟 3：設定專案設定檔 (package.json)
編輯專案根目錄下的 package.json，配置專案基本資訊、主頁網址以及部署腳本（scripts）。

vim package.json

package.json 完整配置範例：

{
  "name": "mindnav-codeagent",
  "version": "1.0.0",
  "description": "基於 **LangGraph** 的多代理協作框架，支援本地模型（GGUF/Ollama）與遠端 API（OpenAI/OpenRouter），提供自動化編碼協作、RAG 知識庫、安全沙盒、Telegram 互動與 Git 審查等功能。",
  "main": "index.js",
  "directories": {
    "doc": "docs",
    "test": "tests"
  },
  "scripts": {
    "test": "echo \"Error: no test specified\" && exit 1",
    "deploy": "cd pages && npm run build && npx gh-pages -d dist"
  },
  "repository": {
    "type": "git",
    "url": "git+https://github.com/gentoobreaking/mindnav-codeagent.git"
  },
  "keywords": [],
  "author": "",
  "license": "ISC",
  "type": "commonjs",
  "bugs": {
    "url": "https://github.com/gentoobreaking/mindnav-codeagent/issues"
  },
  "homepage": "https://github.com/gentoobreaking/mindnav-codeagent#readme",
  "dependencies": {
    "gh-pages": "^6.3.0"
  }
}

------------------------------
## 📦 步驟 4：執行自動化部署
執行以下指令，系統會自動切換至 pages 目錄、建構靜態檔案（npm run build），並將產出的 dist 資料夾內容推送到 GitHub 的 gh-pages 分支。

npm run deploy

------------------------------
## 🌐 成果檢視：網頁預覽網址
部署成功後，專案靜態網頁將可透過以下網址格式進行存取：

* 通用網址格式：
https://<username>.github.io/<repository>
* 本專案預覽網址：
https://gentoobreaking.github.io/mindnav-codeagent

------------------------------

