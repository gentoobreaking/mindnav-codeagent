# Doc TOOLS

## 可用工具

### File Tools
- `read_file`: 讀取檔案
- `write_file`: 建立文件

### Search Tool
- `glob_file`: 路徑匹配

## 使用規範

### 文件生成
```
docs/
├── README.md       # 專案說明
├── API.md          # API 文件
├── CHANGELOG.md    # 變更日日誌
└── CONTRIBUTING.md # 貢獻指南
```

## 權限對照表

| 工具 | Doc 權限 |
|------|---------|
| read_file | ✅ allow |
| write_file | ✅ allow |
| glob_file | ✅ allow |
