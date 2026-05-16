# gitignore 双重隐身事故复盘

**日期**: 2026-05-16
**触发**: 用户发现 `BaiduOKR_WeeklyReport/config/prompts/*.md` 在重构期被静默删除，从备份目录恢复

## 一、什么是"双重隐身"

任何文件同时满足：
1. 被 .gitignore 命中（git status / git ls-files 不显示）
2. 从未被 git track 过（git history 找不到）

= **双重隐身**。这种文件被 rm 时 git 完全无感知，重构期目录搬迁稍有疏忽即丢失，且没有任何 git 工具能事后定位"何时被删"。

## 二、本次审计发现的隐身业务文件

| 文件 | ignore 来源 | 性质 |
|---|---|---|
| `BaiduOKR/config/prompts/*.md` | 元仓裸通配 `prompts/`（已 0a2d353 锚定修复） | 业务 prompt 模板，已恢复入仓 |
| `BaiduOKR/config/config.json` | 子模块 `:53 config/config.json` | 业务配置 + api_key |
| `MultiLLMSearch/config/config.json` | 子模块 `:3 config/config.json` | 业务配置 + 13 平台 + 内部 GUID |
| `libs/src/libs/config/config.json` | 子模块 `:18 src/libs/config/`（**整目录通吃**） | 业务配置（脱敏 template 风格）|
| `ABPltf/.ai_config.json` | 子模块 `:8 *.json`（**裸通配**） | 业务配置 + api_key |

## 三、根因（不是 prompts 模式，而是更普遍的反模式）

**原项目作者把"含密钥"和"含业务配置"两件事不加区分地一起 ignore 了。**

具体表现：
- 看到 config.json 里有 api_key → 把整个 config.json ignore（应该只 ignore key 本身）
- 用 GitHub 模板 .gitignore，把 `*.json` / `config/` 这类裸通配带入项目
- 没有补 .template.json 兜底机制

## 四、本次修复

### 4.1 三层保护落地

| 层 | 动作 | 保护什么 |
|---|---|---|
| 1 | 4 份 `*.template.json` 入仓（脱敏 api_key） | 结构骨架不丢，新机器能从 template 重建 |
| 2 | 修窄各子模块 .gitignore：`src/libs/config/` → `src/libs/config/config.json`；`*.json` → `.ai_config.json` | 真实 config 仍 ignore（保密钥），但裸通配/整目录通吃消除，新业务文件不再隐身 |
| 3 | 元仓 .gitignore 顶部加铁律 banner + lessons 沉淀 + auto-memory feedback | 防止未来新增规则重蹈覆辙 |

### 4.2 .gitignore 两条铁律（写入元仓 .gitignore 顶部）

1. **禁止裸通配**（如 `*.json`、`history/`、`prompts/`）—— 必须路径锚定到具体目录
2. **业务配置永远入仓**；仅密钥单独 ignore，并以 `.template.json` 提供脱敏骨架

## 五、强制审计流程（重构期必跑）

任何"目录搬迁 / 子模块拆分 / 大规模 mv-rm" 动作开始前：

```bash
# 在元仓和每个子模块都跑一次，列出所有"被 ignore 的 working tree 文件"
git ls-files --others --ignored --exclude-standard
```

人工目检清单，区分：
- ✅ runtime / 构建产物 → 可继续 ignore
- ⚠️ 业务配置 / 用户数据 → **必须先备份并提示用户**，绝不 rm

## 六、留作后续观察

元仓 .gitignore 仍存在裸通配（`history/`、`screenshots/`、`Default/`、`BrowserMetrics/` 等），但当前**仅命中已整体 ignore 的 `phase8_backup/`**，未实际伤害业务文件。出于"最小变更"原则保留现状，但加 banner 警示。下次新建子模块 / 新建业务目录前需重新评估。

## 七、关联事故

- 2026-03-18 元仓初始入仓即埋下裸通配 `prompts/`
- 2026-05-15 拆 BaiduOKR submodule 时 prompts/ 目录被静默删
- 2026-05-15 d40ab55 子模块 commit + 0a2d353 元仓 commit 联合修复 prompts 案
- 2026-05-16 用户主动追问"是否还有同模式问题"，引发本次全量审计
