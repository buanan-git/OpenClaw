# 配置管理改进方案

## 问题分析

当前配置管理存在以下问题：

1. **配置文件双份**
   - `config/config.json` (EXE同级，可写)
   - `_internal/config/config.json` (打包资源，只读)

2. **路径查找过于复杂**
   - `ConfigLoader._find_project_root()` 有多层回退逻辑
   - `ConfigLoader._find_config_file()` 搜索多个位置
   - 容易导致读取错误的文件

3. **单例缓存导致配置不刷新**
   - 用户保存 API Key 后，缓存的单例仍持有旧值

## 改进方案

### 核心原则：单一配置来源

```
┌─────────────────────────────────────────────────────────────────┐
│                         打包后目录结构                            │
├─────────────────────────────────────────────────────────────────┤
│  MultiLLMSearch.exe                                              │
│  config/                                                          │
│    └── config.json    ← 唯一配置来源（运行时创建）               │
│  _internal/                                                       │
│    └── config/                                                    │
│          └── config.json  ← 空模板（仅用于首次复制）             │
└─────────────────────────────────────────────────────────────────┘
```

### 实施步骤

#### Step 1: main.py 启动逻辑（已完成）
- 检查 EXE 同级 `config/config.json` 是否存在
- 不存在则从 `_internal/config/config.json` 复制模板
- 设置 `os.environ["PROJECT_ROOT"] = BASE_DIR`

#### Step 2: 简化 ConfigLoader

```python
class ConfigLoader:
    def __init__(self, script_name: str = None):
        if hasattr(self, 'initialized') and self.initialized:
            return

        self.is_frozen = getattr(sys, 'frozen', False)
        self.script_name = script_name or Path(sys.argv[0]).stem

        # 简化：直接使用 PROJECT_ROOT 环境变量
        env_root = os.environ.get("PROJECT_ROOT")
        if env_root:
            self.project_root = Path(env_root)
        elif self.is_frozen:
            self.project_root = Path(sys.executable).parent
        else:
            # 开发环境：向上查找 config/
            self.project_root = self._find_project_root_dev()

        # 配置文件路径固定
        self.config_file = self.project_root / "config" / "config.json"
        self.config = self._load_config()
        self.initialized = True

    def _find_project_root_dev(self):
        """仅开发环境使用：向上查找包含 config/ 的目录"""
        current = Path(__file__).parent
        for _ in range(4):
            if (current / "config").exists():
                return current
            parent = current.parent
            if parent == current:
                break
            current = parent
        return current
```

#### Step 3: 移除 clear_cache 逻辑

由于每次创建 `UnifiedAPIClient` 时都会调用 `ConfigLoader.clear_cache()`，
这实际上是"伪单例"模式。

**更好的方案：ConfigLoader 不使用单例，直接每次读取配置文件**

```python
class ConfigLoader:
    _instance = None  # 移除单例

    def __init__(self, script_name: str = None):
        # 每次都重新加载，确保获取最新配置
        ...
```

或者保留单例但提供 `reload()` 方法：
```python
def reload(self):
    """重新加载配置"""
    self.config = self._load_config()
    return self
```

## 推荐方案

**最终采用：非单例模式 + 环境变量定位**

```python
# llmapi_v10.py
class UnifiedAPIClient:
    def __init__(self, platform: str):
        self.platform = platform
        # 每次创建客户端时重新加载配置（非单例）
        self._config_loader = ConfigLoader("llm_api")
        self.platform_config = self._config_loader.get_platform_config(platform)
        ...
```

## 文件修改清单

1. **config_loader.py**
   - 简化 `_find_project_root()`，优先使用 `PROJECT_ROOT`
   - 简化 `_find_config_file()`，固定路径
   - 移除单例模式或添加 `reload()` 方法

2. **llmapi_v10.py**
   - 移除 `ConfigLoader.clear_cache()` 调用
   - 直接创建新的 `ConfigLoader` 实例

3. **build.py**
   - 打包时 `_internal/config/config.json` 保留空模板
   - 不再复制到 EXE 同级（由 main.py 运行时处理）

## 当前临时修复（已应用）

1. ✅ `main.py` - 启动时复制配置模板
2. ✅ `config_loader.py` - 添加 `clear_cache()` 方法
3. ✅ `llmapi_v10.py` - 创建客户端时调用 `clear_cache()`
4. ✅ `_internal/config/config.json` - 同步 API Key
