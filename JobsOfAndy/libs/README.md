# libs/ — 共享模块统一管理

跨项目共享的 Python 模块唯一源头。各项目通过 `sys.path` 或 build 脚本引用此处文件。

## 目录结构

```
libs/
├── tokenless/
│   ├── config_loader.py      # 通用配置加载器 + 日志器
│   ├── llmapi_v10.py         # LLM API 客户端（多平台）
│   └── llmchat_final.py      # LLM Web 自动化（表单填写）
├── browser/
│   └── browser_automation.py  # 浏览器自动化基础库
└── README.md
```

## 使用方

| 模块 | BaiduOKR_WeeklyReport | TokenLess |
|------|----------------------|-----------|
| config_loader.py | Y | Y |
| llmapi_v10.py | Y (via build) | Y |
| llmchat_final.py | Y (via build) | Y |
| browser_automation.py | Y | Y |

## 规则

1. **此处是唯一源头** — 不要在各项目 `scripts/` 下放同名副本
2. build.py 从此处复制文件到 release 包
3. 开发时通过 `sys.path.insert` 引用
4. 各项目专属配置在各自的 `config/config.json` 中，不在 config_loader.py 里
