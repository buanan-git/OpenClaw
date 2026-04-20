# libs/ 目录公共组件排查报告

## 排查结果

### 目录结构
```
D:\OpenClaw\JobsOfAndy\libs\
├── tokenless/                    # 无需 Token 的共享库
│   ├── config_loader.py          # ✅ 配置加载器（已修复）
│   ├── llmapi_v10.py             # ✅ API 调用客户端（已修复）
│   └── llmchat_final.py          # ✅ Web 平台自动化（已修复）
│
└── browser/                      # 浏览器相关共享库
    ├── browser_automation.py     # ✅ 浏览器管理
    └── kb_publisher.py           # ✅ 知识库发布
```

### 修复状态

| 文件 | 修复内容 | 状态 |
|------|---------|------|
| `config_loader.py` | 添加 `clear_cache()` 和 `reload()` 方法 | ✅ 已修复 |
| `llmapi_v10.py` | `UnifiedAPIClient.__init__` 调用 `ConfigLoader.clear_cache()` | ✅ 已修复 |
| `llmchat_final.py` | DeepSeek `find_input_box` 选择器与 `check_login_status` 一致 | ✅ 已修复 |

### build.py 配置验证

```python
SHARED_LIBS = {
    "tokenless": [
        "config_loader.py",
        "llmapi_v10.py",
        "llmchat_final.py",
    ],
    "browser": [
        "browser_automation.py",
        "kb_publisher.py",
    ],
}
```

**与实际文件完全匹配 ✅**

### 关键修复详情

#### 1. config_loader.py（行 22-36）
```python
@classmethod
def clear_cache(cls):
    """清除单例缓存，强制下次调用时重新加载配置"""
    cls._instance = None

@classmethod
def reload(cls):
    """重新加载配置（清除缓存并返回新实例）"""
    cls.clear_cache()
    return cls()
```

#### 2. llmapi_v10.py（行 56-71）
```python
def __init__(self, platform: str):
    self.platform = platform
    # 强制重新加载配置，确保获取最新的 API Key
    ConfigLoader.clear_cache()
    _loader = ConfigLoader("llm_api")
    self.platform_config = _loader.get_platform_config(platform)
    ...
    # 调试输出
    print(f"[{self.platform} API] 配置文件路径: {_loader.config_file}", flush=True)
    print(f"[{self.platform} API] API Key 状态: {'已配置' if self.api_key else '未配置'}", flush=True)
```

#### 3. llmchat_final.py - DeepSeek find_input_box（行 2903-2922）
```python
quick_selectors = [
    'textarea[placeholder*="消息"]',  # 新增 - DeepSeek 当前 placeholder
    'textarea[placeholder*="问"]',    # 新增
    'textarea[placeholder*="输入"]',
    'textarea[placeholder*="提问"]',
    'textarea[placeholder*="发送"]',  # 新增
    'div[contenteditable="true"]',    # 新增
    'textarea.ds-textarea',           # 新增
    '.ds-chat-input textarea',        # 新增
    '#chat-input',                    # 新增
    'textarea:visible'
]
```

### 数据流

```
┌─────────────────────────────────────────────────────────────────────┐
│                         配置数据流                                    │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Web UI 保存 API Key                                                 │
│         │                                                           │
│         ▼                                                           │
│  EXE同级/config/config.json  ←───────────── 唯一配置来源             │
│         │                                                           │
│         ▼                                                           │
│  main.py 设置 os.environ["PROJECT_ROOT"] = BASE_DIR                 │
│         │                                                           │
│         ▼                                                           │
│  ConfigLoader 使用 PROJECT_ROOT 定位 config/                        │
│         │                                                           │
│         ▼                                                           │
│  UnifiedAPIClient 调用 ConfigLoader.clear_cache()                   │
│         │                                                           │
│         ▼                                                           │
│  读取最新配置，包括新保存的 API Key                                   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 结论

所有 libs/ 目录下的公共组件源文件都已正确修复，是代码的唯一真实来源。

打包流程：
1. `build.py` 从 `libs/tokenless/` 和 `libs/browser/` 复制文件到 `build/staging/scripts/`
2. PyInstaller 打包 `staging/` 目录
3. `--export-mac` 时优先从 `build/staging/scripts/` 复制（包含最新修复）
