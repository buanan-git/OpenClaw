#!/usr/bin/env python3
"""
kb_publisher.py — 百度知识库 (ku.baidu-int.com) 通用发布工具

支持三级页面结构：父页面 > 专题页面 > 话题页面
作为公共模块供多个项目调用，定制化内容通过配置驱动。

使用方式：
    from kb_publisher import KBPublisher

    publisher = KBPublisher(config=full_config_dict, project_root="/path/to/project")
    # 不需要预先启动浏览器，API 优先，仅在需要时启动浏览器
    result = await publisher.create_page(parent_url, title="标题", content="内容")
    # 或
    result = await publisher.publish_hierarchical(parent_url, topic_title, pages)
    await publisher.close()

工作流程：
    1. 优先尝试 API 创建文档（无需浏览器）
    2. 如果 API 返回认证错误或不可用，自动启动浏览器
    3. 用户在浏览器窗口完成登录后，继续使用浏览器自动化

配置（config.json 中的 knowledge_base 节）：
    "knowledge_base": {
        "enabled": true,
        "parent_url": "https://ku.baidu-int.com/d/xxxxx",
        "repository_guid": "xxx",  # 可选，API 创建时使用
        "parent_doc_guid": "xxx",  # 可选，API 创建时使用
        "username": "xxx",         # 可选，API 创建时使用
        "chrome_data_dir": "chrome_data_KB",
        "state_file": "config/browser_state_KB.json",
        "selectors": { ... },
        "timeouts": { ... }
    }
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from datetime import datetime

# 导入同目录下的 BrowserManager
from browser_automation import BrowserManager, iprint, dprint, set_debug


class KBPublisher:
    """百度知识库发布器 — 通用公共工具"""

    def __init__(self, config: dict, project_root: str):
        """
        Args:
            config: 完整配置字典，需包含 knowledge_base 节
            project_root: 项目根目录（用于解析相对路径）
        """
        self.project_root = os.path.abspath(project_root)
        self.kb_config = config.get("knowledge_base", {})
        self.browser_mgr = None
        self.page = None
        self._debug = config.get("logging", {}).get("debug", False)

        # 从配置中提取路径
        chrome_data = self.kb_config.get("chrome_data_dir", "chrome_data_KB")
        state_file = self.kb_config.get("state_file", "config/browser_state_KB.json")

        self._chrome_data_dir = os.path.join(self.project_root, chrome_data)
        self._state_file = os.path.join(self.project_root, state_file)
        self._parent_url = self.kb_config.get("parent_url", "")

        # 选择器配置（全部可通过 config 覆盖）
        selectors = self.kb_config.get("selectors", {})
        self.sel = {
            "sidebar_node": selectors.get("sidebar_node",
                ".catalog-tree .tree-node-content, .tree-node-content"),
            "add_button": selectors.get("add_button",
                "[class*='tree-node'] [class*='add'], .tree-node-actions button"),
            "new_doc_option": selectors.get("new_doc_option", "text=新建文档"),
            "title_input": selectors.get("title_input",
                "[data-placeholder*='标题'], h1[contenteditable], .doc-title [contenteditable], .title-input"),
            "content_editor": selectors.get("content_editor",
                ".ProseMirror, .ql-editor, [contenteditable='true'][class*='editor'], .doc-content [contenteditable]"),
            "save_indicator": selectors.get("save_indicator",
                "text=已保存, [class*='saved'], [class*='save-status']"),
        }

        # 超时配置（秒）- 优化后的默认值
        timeouts = self.kb_config.get("timeouts", {})
        self.timeout = {
            "page_load": timeouts.get("page_load", 10),
            "auto_save_wait": timeouts.get("auto_save_wait", 3),
            "between_pages": timeouts.get("between_pages", 1),
            "selector": timeouts.get("selector", 5),
        }

        # 运行时状态
        self._current_parent_url = ""  # create_page 时记录，供 _click_add_new_doc 验证跳转

        # 调试截图目录
        self._debug_dir = os.path.join(self.project_root, "browser_debug", "kb")

        # API 客户端（优先使用 API，失败则 fallback 到浏览器）
        self._api_client = None
        self._api_failed = False  # 标记 API 是否已失败（避免重复尝试）
        self._browser_started = False  # 标记浏览器是否已启动
        self._auth_error_detected = False  # 标记是否检测到认证错误

    def _is_auth_error(self, error: str) -> bool:
        """判断错误是否为认证/登录相关错误

        Args:
            error: 错误信息字符串

        Returns:
            True 如果需要登录
        """
        if not error:
            return False

        error_lower = error.lower()
        auth_indicators = [
            "unauthorized", "401", "403", "forbidden",
            "token", "auth", "login", "登录", "认证",
            "权限", "无权", "未登录", "session", "expired"
        ]
        return any(ind in error_lower for ind in auth_indicators)

    def _get_api_client(self):
        """获取 API 客户端（懒加载）

        Returns:
            KuApiClient 或 None（如果不可用）
        """
        if self._api_client is None and not self._api_failed:
            try:
                # frozen 环境：ku_api_client.py 已打包到 _MEIPASS/scripts/，直接可 import
                # dev 环境：从 libs/browser/ku-doc-manage/scripts/ 加载
                is_frozen = getattr(sys, 'frozen', False)
                if not is_frozen:
                    libs_dir = Path(self.project_root).parent / "libs" / "browser" / "ku-doc-manage" / "scripts"
                    if libs_dir.exists():
                        sys.path.insert(0, str(libs_dir))
                from ku_api_client import KuApiClient
                self._api_client = KuApiClient()
                iprint("[KB] API 客户端初始化成功")
            except Exception as e:
                iprint(f"[KB] API 客户端初始化失败: {e}，将使用浏览器模式")
                self._api_failed = True
        return self._api_client

    def _create_page_via_api(self, title: str, content: str, parent_doc_guid: str = None) -> dict:
        """通过 API 创建文档

        Args:
            title: 文档标题
            content: 文档内容
            parent_doc_guid: 父文档 ID（可选）

        Returns:
            {"success": bool, "page_url": str|None, "doc_guid": str|None, "error": str|None}
        """
        client = self._get_api_client()
        if not client:
            return {"success": False, "page_url": None, "doc_guid": None, "error": "API 客户端不可用"}

        try:
            # 获取配置
            repository_guid = self.kb_config.get("repository_guid")
            parent_guid = parent_doc_guid or self.kb_config.get("parent_doc_guid")
            username = self.kb_config.get("username") or os.environ.get("SANDBOX_USERNAME") or os.environ.get("BAIDU_CC_USERNAME")

            # 确保 username 非空并设置环境变量（KuApiClient 内部会用到）
            if username:
                os.environ["SANDBOX_USERNAME"] = username
            else:
                # 尝试从 token 文件名推断用户名
                import glob
                token_files = glob.glob(str(Path.home() / ".config" / "uuap" / ".eac_ugate_token_*"))
                if token_files:
                    username = Path(token_files[0]).name.replace(".eac_ugate_token_", "")
                    os.environ["SANDBOX_USERNAME"] = username
                    iprint(f"[KB-API] 从 token 文件推断用户名: {username}")

            if not repository_guid and username:
                # 尝试获取个人知识库
                user_info = client.query_user_info(username)
                if user_info.get("returnCode") == 200:
                    repository_guid = user_info.get("result", {}).get("userPersonalRepo", {}).get("repositoryGuid")
                    iprint(f"[KB-API] 获取个人知识库: {repository_guid}")

            if not repository_guid:
                return {"success": False, "page_url": None, "doc_guid": None, "error": "未配置知识库ID"}

            iprint(f"[KB-API] 创建文档: {title}")
            result = client.create_doc(
                repository_guid=repository_guid,
                creator_username=username,
                title=title,
                content=content,
                parent_doc_guid=parent_guid
            )

            if result.get("returnCode") == 200:
                doc_guid = result.get("result", {}).get("docGuid")
                page_url = result.get("result", {}).get("url")
                iprint(f"[KB-API] 文档创建成功: {doc_guid}")
                return {"success": True, "page_url": page_url, "doc_guid": doc_guid, "error": None}
            else:
                error_msg = result.get("returnMessage") or result.get("msg") or str(result)
                iprint(f"[KB-API] 文档创建失败: {error_msg}")
                return {"success": False, "page_url": None, "doc_guid": None, "error": error_msg}

        except Exception as e:
            error_str = str(e)
            iprint(f"[KB-API] 创建文档异常: {e}")

            # 检查是否为临时性网络错误（可重试）
            retry_errors = ["Connection aborted", "ConnectionResetError", "10054", "远程主机强迫关闭"]
            is_temporary = any(err in error_str for err in retry_errors)

            return {
                "success": False,
                "page_url": None,
                "doc_guid": None,
                "error": str(e),
                "is_temporary_error": is_temporary  # 标记是否为临时性错误
            }

    def _update_page_via_api(self, doc_guid: str, content: str) -> dict:
        """通过 API 更新文档

        支持 Markdown 内容：自动转换为知识库编辑器支持的 JSON 格式。

        Args:
            doc_guid: 文档 ID
            content: 新内容（支持 Markdown 格式）

        Returns:
            {"success": bool, "error": str|None}
        """
        client = self._get_api_client()
        if not client:
            return {"success": False, "error": "API 客户端不可用"}

        try:
            username = self.kb_config.get("username") or os.environ.get("SANDBOX_USERNAME") or os.environ.get("BAIDU_CC_USERNAME")

            # 确保 username 非空并设置环境变量（与 _create_page_via_api 保持一致）
            if username:
                os.environ["SANDBOX_USERNAME"] = username
            else:
                import glob
                token_files = glob.glob(str(Path.home() / ".config" / "uuap" / ".eac_ugate_token_*"))
                if token_files:
                    username = Path(token_files[0]).name.replace(".eac_ugate_token_", "")
                    os.environ["SANDBOX_USERNAME"] = username
                    iprint(f"[KB-API] 从 token 文件推断用户名: {username}")

            # 检测内容是否为 Markdown 格式，自动转换为 JSON
            is_markdown = self._is_markdown_content(content)
            if is_markdown:
                iprint("[KB-API] 检测到 Markdown 内容，转换为 JSON 格式...")
                json_content = self._markdown_to_json(content)
                iprint(f"[KB-API] 转换完成，共 {len(json_content)} 个元素")
            else:
                json_content = [{"type": "paragraph", "children": [{"text": content}]}]

            # 使用 cover 模式覆盖全文
            operations = [{
                "mode": "cover",
                "withNewCard": True,
                "json": json_content
            }]

            iprint(f"[KB-API] 更新文档: {doc_guid}")
            result = client.editor_ku_page(
                doc_guid=doc_guid,
                editor_username=username,
                operations=operations,
                publish=True
            )

            if result.get("returnCode") == 200:
                iprint(f"[KB-API] 文档更新成功")
                return {"success": True, "error": None}
            else:
                error_msg = result.get("returnMessage") or result.get("msg") or str(result)
                iprint(f"[KB-API] 文档更新失败: {error_msg}")
                return {"success": False, "error": error_msg}

        except Exception as e:
            iprint(f"[KB-API] 更新文档异常: {e}")
            return {"success": False, "error": str(e)}

    def _is_markdown_content(self, content: str) -> bool:
        """检测内容是否为 Markdown 格式

        Args:
            content: 内容字符串

        Returns:
            True 如果内容包含 Markdown 语法
        """
        if not content:
            return False

        # Markdown 特征检测
        md_patterns = [
            '# ',      # 标题
            '## ',     # 二级标题
            '### ',    # 三级标题
            '**',      # 粗体
            '__',      # 粗体
            '* ',      # 无序列表
            '- ',      # 无序列表
            '1. ',     # 有序列表
            '```',     # 代码块
            '|',       # 表格
            '---',     # 分隔线
            '[](',     # 链接
            '![](',    # 图片
            '> ',      # 引用
        ]

        for pattern in md_patterns:
            if pattern in content:
                return True

        return False

    def _markdown_to_json(self, markdown_content: str) -> list:
        """将 Markdown 内容转换为知识库编辑器支持的 JSON 格式

        Args:
            markdown_content: Markdown 格式的内容

        Returns:
            知识库编辑器支持的 JSON 元素数组
        """
        import re

        json_elements = []
        lines = markdown_content.split('\n')
        i = 0

        while i < len(lines):
            line = lines[i]

            # 跳过空行
            if not line.strip():
                i += 1
                continue

            # 标题
            heading_match = re.match(r'^(#{1,6})\s+(.+)$', line)
            if heading_match:
                level = len(heading_match.group(1))
                text = heading_match.group(2).strip()
                json_elements.append({
                    "type": "heading",
                    "level": level,
                    "children": [{"text": text}]
                })
                i += 1
                continue

            # 代码块
            if line.strip().startswith('```'):
                code_lines = []
                language = line.strip()[3:].strip() or "plain"
                i += 1
                while i < len(lines) and not lines[i].strip().startswith('```'):
                    code_lines.append(lines[i])
                    i += 1
                i += 1  # 跳过结束的 ```

                json_elements.append({
                    "type": "block-code",
                    "language": language,
                    "children": [{
                        "type": "block-code-line",
                        "children": [{"text": code_line}],
                        "textIndent": 0,
                        "textAlign": "left"
                    } for code_line in code_lines]
                })
                continue

            # 无序列表
            if re.match(r'^[\*\-]\s+', line):
                list_items = []
                while i < len(lines) and re.match(r'^[\*\-]\s+', lines[i]):
                    text = re.sub(r'^[\*\-]\s+', '', lines[i])
                    list_items.append({
                        "type": "unordered-list-item",
                        "depth": 0,
                        "children": [{"text": text}]
                    })
                    i += 1
                json_elements.extend(list_items)
                continue

            # 有序列表
            if re.match(r'^\d+\.\s+', line):
                list_items = []
                index = 1
                while i < len(lines) and re.match(r'^\d+\.\s+', lines[i]):
                    text = re.sub(r'^\d+\.\s+', '', lines[i])
                    list_items.append({
                        "type": "ordered-list-item",
                        "depth": 0,
                        "index": index,
                        "children": [{"text": text}]
                    })
                    index += 1
                    i += 1
                json_elements.extend(list_items)
                continue

            # 引用
            if line.strip().startswith('>'):
                text = line.strip()[1:].strip()
                json_elements.append({
                    "type": "blockquote",
                    "children": [{"text": text}]
                })
                i += 1
                continue

            # 表格（简化处理）
            if '|' in line and line.strip().startswith('|'):
                # 收集表格行
                table_lines = []
                while i < len(lines) and '|' in lines[i]:
                    table_lines.append(lines[i])
                    i += 1
                # 简化：将表格转为普通段落
                table_text = '\n'.join(table_lines)
                json_elements.append({
                    "type": "paragraph",
                    "children": [{"text": table_text}]
                })
                continue

            # 分隔线
            if re.match(r'^-{3,}$|^\*{3,}$', line.strip()):
                json_elements.append({
                    "type": "divider"
                })
                i += 1
                continue

            # 普通段落
            paragraph_lines = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r'^(#|```|[\*\-]|\d+\.|>|---|\*{3})', lines[i]):
                paragraph_lines.append(lines[i])
                i += 1

            paragraph_text = '\n'.join(paragraph_lines)
            # 处理行内格式（粗体、斜体、链接等）
            json_elements.append({
                "type": "paragraph",
                "children": [{"text": paragraph_text}]
            })

        return json_elements

    @staticmethod
    def _extract_doc_guid_from_url(url: str) -> str:
        """从 URL 提取文档 ID

        URL 格式: https://ku.baidu-int.com/knowledge/xxx/yyy/zzz/docGuid
        或: https://ku.baidu-int.com/d/docGuid

        Returns:
            doc_guid 或 None
        """
        try:
            from urllib.parse import urlparse
            path = urlparse(url).path
            # 格式1: /d/docGuid
            if "/d/" in path:
                return path.split("/d/")[-1].split("/")[0].split("?")[0]
            # 格式2: /knowledge/a/b/c/docGuid
            parts = path.strip("/").split("/")
            if len(parts) >= 4:
                return parts[-1].split("?")[0]
            return None
        except:
            return None

    async def ensure_browser(self) -> bool:
        """启动或重连 KB 专用 Chrome 实例

        首次运行时会打开浏览器窗口，用户需要手动登录百度SSO。
        后续运行会自动复用已有的 Chrome 实例和登录态。

        Returns:
            True 如果浏览器就绪
        """
        if self._browser_started and self.page:
            return True

        # 创建 BrowserManager，使用 KB 专属隔离路径
        self.browser_mgr = BrowserManager(
            chrome_path=None,  # 自动检测
            debug_dir=self._chrome_data_dir,
            headless=False,  # KB 需要有头模式（首次登录）
            screenshot_on_error=True,
            state_file=self._state_file,
        )

        # 尝试重连已有浏览器
        if self.browser_mgr.load_state():
            iprint("[KB] 发现已有浏览器状态，尝试重连...")
            if await self.browser_mgr.connect_to_existing():
                self.page = self.browser_mgr.page
                self._browser_started = True
                iprint("[KB] 成功重连到已有浏览器")
                return True
            iprint("[KB] 重连失败，将启动新浏览器")

        # 启动新浏览器
        iprint("[KB] 启动 KB 专用浏览器...")
        success = await self.browser_mgr.launch_new(url=self._parent_url)
        if success:
            self.page = self.browser_mgr.page
            self._browser_started = True
            iprint("[KB] 浏览器已启动。如果需要登录，请在浏览器窗口手动完成登录。")
            return True

        iprint("[KB] 浏览器启动失败")
        return False

    async def create_page(self, parent_url: str, title: str, content: str) -> dict:
        """在指定父页面下创建新文档

        优先使用 API 创建，失败则按需启动浏览器进行自动化。

        Args:
            parent_url: 父页面 URL（新文档将创建在此页面下）
            title: 文档标题
            content: 文档内容（Markdown 文本）

        Returns:
            {"success": bool, "page_url": str|None, "error": str|None}
        """
        # 1. 优先尝试 API 创建（带重试）
        if not self._api_failed:
            max_retries = 2  # 最多重试2次
            for attempt in range(max_retries + 1):
                iprint(f"[KB] 尝试通过 API 创建文档{' (重试 ' + str(attempt) + ')' if attempt > 0 else ''}...")
                # 从 parent_url 提取 parent_doc_guid
                parent_doc_guid = self._extract_doc_guid_from_url(parent_url)
                api_result = self._create_page_via_api(title, content, parent_doc_guid)
                if api_result["success"]:
                    return api_result

                error = api_result.get("error", "")
                is_temporary = api_result.get("is_temporary_error", False)

                # 临时性网络错误，等待后重试
                if is_temporary and attempt < max_retries:
                    wait_time = 2 * (attempt + 1)  # 递增等待时间：2s, 4s
                    iprint(f"[KB] 检测到临时性网络错误，{wait_time}秒后重试...")
                    await asyncio.sleep(wait_time)
                    continue

                iprint(f"[KB] API 创建失败: {error}")

                # 检查是否为认证错误
                if self._is_auth_error(error):
                    iprint("[KB] 检测到认证错误，需要启动浏览器进行登录")
                    self._auth_error_detected = True
                else:
                    iprint("[KB] fallback 到浏览器模式")
                break  # 非临时性错误或重试次数用尽，跳出循环

        # 2. API 失败，按需启动浏览器
        if not self.page:
            iprint("[KB] 启动浏览器以完成操作...")
            if not await self.ensure_browser():
                return {"success": False, "page_url": None, "error": "浏览器启动失败"}

        try:
            # Step 1: 导航到父页面
            iprint(f"[KB] 导航到父页面: {parent_url}")
            if not await self._navigate_to(parent_url):
                return {"success": False, "page_url": None, "error": "导航到父页面失败"}

            # 记录导航后的 URL（规范化后用于比对）
            url_before = self.page.url
            self._current_parent_url = url_before  # 供 _click_add_new_doc 内部验证使用

            # Step 2: 在侧边栏 hover 节点 → 点击 + → 新建文档
            iprint(f"[KB] 创建新文档: {title}")
            if not await self._click_add_new_doc():
                return {"success": False, "page_url": None, "error": "新建文档失败（侧边栏 hover→+→新建文档）"}

            # Step 2.5: 验证页面已跳转到新文档（URL 应与父页面不同）
            # 智能等待跳转完成：先立即检查，再轮询
            url_after = self.page.url
            if self._is_same_page(url_before, url_after):
                # URL未变化，等待跳转（最多5秒，每0.2秒检查一次）
                for i in range(25):
                    await asyncio.sleep(0.2)
                    url_after = self.page.url
                    if not self._is_same_page(url_before, url_after):
                        break

            if self._is_same_page(url_before, url_after):
                iprint(f"[KB] 警告: 新建文档后 URL 未变化，可能仍停留在父页面")
                iprint(f"[KB]   before: {url_before}")
                iprint(f"[KB]   after:  {url_after}")
                await self._save_debug_screenshot("new_doc_url_unchanged")
                return {"success": False, "page_url": None,
                        "error": "新建文档后页面未跳转，可能创建失败"}

            iprint(f"[KB] 新文档页面: {url_after}")

            # Step 3: 等待新页面加载（智能等待编辑器出现）
            iprint("[KB] 等待新页面加载...")
            try:
                # 等待编辑器出现，最多5秒，使用 attached 而非 visible
                await self.page.wait_for_selector(
                    "[class*='editor'][contenteditable='true'], .mp-editor-container[contenteditable='true']",
                    timeout=5000,
                    state="attached"
                )
                # 额外等待让页面稳定
                await asyncio.sleep(0.5)
                iprint("[KB] 编辑器已加载")
            except Exception:
                # 超时也继续，后续步骤会处理
                iprint("[KB] 等待编辑器超时，继续尝试...")

            # Step 4: 新版 UI 创建后已处于编辑模式，直接填写标题
            # 旧版 UI 需要点击编辑按钮，这里先尝试检测是否需要
            if not await self._check_edit_mode():
                iprint("[KB] 点击编辑按钮...")
                if not await self._click_edit_button():
                    await self._save_debug_screenshot("edit_button_failed")
                    return {"success": False, "page_url": None, "error": "点击编辑按钮失败"}
                # 等待编辑器进入可编辑状态
                try:
                    await self.page.wait_for_selector(
                        "[class*='editor'][contenteditable='true'], .mp-editor-container[contenteditable='true']",
                        timeout=3000,
                        state="attached"
                    )
                    await asyncio.sleep(0.3)
                except Exception:
                    pass  # 继续尝试

            # Step 5: 填写标题
            iprint(f"[KB] 填写标题: {title}")
            if not await self._fill_title(title):
                await self._save_debug_screenshot("fill_title_failed")
                return {"success": False, "page_url": None, "error": "填写标题失败"}

            # Step 6: 填写内容
            iprint(f"[KB] 填写内容 ({len(content)} 字符)...")
            if not await self._fill_content(content):
                await self._save_debug_screenshot("fill_content_failed")
                return {"success": False, "page_url": None, "error": "填写内容失败"}

            # Step 7: 点击"发布"按钮保存内容（知识库没有自动保存，必须手动发布）
            iprint("[KB] 点击发布按钮...")
            if not await self._click_publish():
                await self._save_debug_screenshot("publish_failed")
                return {"success": False, "page_url": None, "error": "点击发布按钮失败"}

            # Step 8: 获取新页面 URL（发布后 URL 可能再次变化）
            page_url = self.page.url
            # 最终验证：确保返回的不是父页面 URL
            if self._is_same_page(parent_url, page_url):
                iprint(f"[KB] 警告: 发布后 URL 仍为父页面，但内容已写入")
                await self._save_debug_screenshot("publish_url_same_as_parent")
            iprint(f"[KB] 文档创建成功: {page_url}")
            return {"success": True, "page_url": page_url, "error": None}

        except Exception as e:
            iprint(f"[KB] 创建文档异常: {e}")
            await self._save_debug_screenshot("create_page_exception")
            return {"success": False, "page_url": None, "error": str(e)}

    async def update_page(self, page_url: str, content: str) -> dict:
        """更新已有页面内容

        优先使用 API 更新，失败则按需启动浏览器进行自动化。

        Args:
            page_url: 目标页面 URL
            content: 新内容（将替换全部现有内容）

        Returns:
            {"success": bool, "error": str|None}
        """
        # 1. 优先尝试 API 更新
        if not self._api_failed:
            iprint("[KB] 尝试通过 API 更新文档...")
            doc_guid = self._extract_doc_guid_from_url(page_url)
            if doc_guid:
                api_result = self._update_page_via_api(doc_guid, content)
                if api_result["success"]:
                    return api_result

                error = api_result.get("error", "")
                iprint(f"[KB] API 更新失败: {error}")

                if self._is_auth_error(error):
                    iprint("[KB] 检测到认证错误，需要启动浏览器进行登录")
                    self._auth_error_detected = True
                else:
                    iprint("[KB] fallback 到浏览器模式")
            else:
                iprint("[KB] 无法从 URL 提取 doc_guid，fallback 到浏览器模式")

        # 2. API 失败，按需启动浏览器
        if not self.page:
            iprint("[KB] 启动浏览器以完成操作...")
            if not await self.ensure_browser():
                return {"success": False, "error": "浏览器启动失败"}

        try:
            if not await self._navigate_to(page_url):
                return {"success": False, "error": "导航到目标页面失败"}

            # 点击编辑按钮进入编辑模式
            if not await self._check_edit_mode():
                if not await self._click_edit_button():
                    return {"success": False, "error": "进入编辑模式失败"}
                # 等待编辑器进入可编辑状态
                try:
                    await self.page.wait_for_selector(
                        "[class*='editor'][contenteditable='true'], .mp-editor-container[contenteditable='true']",
                        timeout=3000,
                        state="attached"
                    )
                    await asyncio.sleep(0.3)
                except Exception:
                    pass  # 继续尝试

            # 找到编辑器并替换内容
            if not await self._fill_content(content, clear_first=True):
                return {"success": False, "error": "更新内容失败"}

            # 点击更新按钮保存
            if not await self._click_publish():
                return {"success": False, "error": "点击更新按钮失败"}

            iprint(f"[KB] 页面更新成功: {page_url}")
            return {"success": True, "error": None}

        except Exception as e:
            iprint(f"[KB] 更新页面异常: {e}")
            return {"success": False, "error": str(e)}

    async def publish_hierarchical(self, parent_url: str, topic_title: str,
                                    pages: list, topic_content: str = "") -> dict:
        """三级发布：在父页面下创建专题页，再在专题下创建多个话题页

        优先使用 API，仅在需要时启动浏览器。

        Args:
            parent_url: 顶级父页面 URL
            topic_title: 专题标题
            pages: 话题列表 [{"title": str, "content": str}, ...]
            topic_content: 专题页面的内容（可选，默认为目录索引）

        Returns:
            {"success": bool, "topic_url": str|None, "page_urls": list, "errors": list}
        """
        # 注意：不再要求浏览器预先启动，create_page 会按需启动
        errors = []
        page_urls = []

        # Step 1: 创建专题页
        if not topic_content:
            # 自动生成目录
            index_lines = [f"# {topic_title}\n"]
            for i, p in enumerate(pages, 1):
                index_lines.append(f"{i}. {p['title']}")
            topic_content = "\n".join(index_lines)

        iprint(f"[KB] === 创建专题: {topic_title} ===")
        topic_result = await self.create_page(parent_url, topic_title, topic_content)
        if not topic_result["success"]:
            return {
                "success": False,
                "topic_url": None,
                "page_urls": [],
                "errors": [f"创建专题页失败: {topic_result['error']}"]
            }

        topic_url = topic_result["page_url"]
        iprint(f"[KB] 专题页已创建: {topic_url}")

        # Step 2: 在专题下逐个创建话题页
        for i, page_data in enumerate(pages):
            await asyncio.sleep(self.timeout["between_pages"])
            iprint(f"[KB] === 创建话题 {i+1}/{len(pages)}: {page_data['title']} ===")

            result = await self.create_page(topic_url, page_data["title"], page_data["content"])
            if result["success"]:
                page_urls.append(result["page_url"])
            else:
                errors.append(f"话题 '{page_data['title']}' 创建失败: {result['error']}")

        success = len(errors) == 0
        iprint(f"[KB] 发布完成: {len(page_urls)} 成功, {len(errors)} 失败")

        # 清晰输出专题页面URL
        if topic_url:
            iprint("")
            iprint("=" * 60)
            iprint(f"[KB] 知识库保存成功！访问地址：")
            iprint(f"[KB] {topic_url}")
            iprint("=" * 60)
            iprint("")

        return {
            "success": success,
            "topic_url": topic_url,
            "page_urls": page_urls,
            "errors": errors,
        }

    async def get_child_pages(self, page_url: str) -> list:
        """获取页面下的子页面列表

        优先使用 API 获取，失败则启动浏览器。

        Args:
            page_url: 父页面 URL

        Returns:
            [{"title": str, "url": str}, ...] 子页面列表
        """
        child_pages = []

        # 1. 优先尝试 API 方式获取子页面列表
        if not self._api_failed:
            iprint("[KB] 尝试通过 API 获取子页面列表...")
            try:
                client = self._get_api_client()
                if client:
                    # 确保 SANDBOX_USERNAME 已设置（_get_headers 内部需要，否则调用 input() 崩溃）
                    _username = self.kb_config.get("username") or os.environ.get("SANDBOX_USERNAME") or os.environ.get("BAIDU_CC_USERNAME")
                    if not _username:
                        import glob
                        _token_files = glob.glob(str(Path.home() / ".config" / "uuap" / ".eac_ugate_token_*"))
                        if _token_files:
                            _username = Path(_token_files[0]).name.replace(".eac_ugate_token_", "")
                            iprint(f"[KB-API] 从 token 文件推断用户名: {_username}")
                    if _username:
                        os.environ["SANDBOX_USERNAME"] = _username
                    else:
                        iprint("[KB-API] 未找到 username，API 调用将失败（请在 config.json 设置 knowledge_base.username）")
                        self._api_failed = True
                        client = None

                if client:
                    # 从 URL 提取 doc_guid 和 repo_id
                    doc_guid = self._extract_doc_guid_from_url(page_url)
                    iprint(f"[KB-API] 从 URL 提取 doc_guid: {doc_guid}")

                    # 获取 repository_guid
                    repository_guid = self.kb_config.get("repository_guid")
                    iprint(f"[KB-API] 配置中的 repository_guid: {repository_guid}")
                    if not repository_guid:
                        username = self.kb_config.get("username") or os.environ.get("SANDBOX_USERNAME")
                        if username:
                            user_info = client.query_user_info(username)
                            if user_info.get("returnCode") == 200:
                                repository_guid = user_info.get("result", {}).get("userPersonalRepo", {}).get("repositoryGuid")
                                iprint(f"[KB-API] 从用户信息获取 repository_guid: {repository_guid}")

                    if repository_guid and doc_guid:
                        # 调用 query_repo 获取文档列表
                        # 方式1: 使用 parentDocGuid 过滤（可能不支持）
                        iprint(f"[KB-API] 调用 query_repo: repo_id={repository_guid}, parent_doc_guid={doc_guid}")
                        result = client.query_repo(
                            repo_id=repository_guid,
                            parent_doc_guid=doc_guid,
                            page_size=100  # 获取足够多的子文档
                        )

                        iprint(f"[KB-API] query_repo 返回: returnCode={result.get('returnCode')}, returnMessage={result.get('returnMessage')}")
                        if result.get("returnCode") == 200:
                            docs = result.get("result", {}).get("data", [])
                            iprint(f"[KB-API] result.data 长度: {len(docs)}")

                            # 调试：打印第一个文档的所有字段
                            if docs:
                                iprint(f"[KB-API] 第一个文档的字段: {list(docs[0].keys())}")
                                iprint(f"[KB-API] 第一个文档内容: {docs[0]}")
                            else:
                                iprint("[KB-API] API 返回空文档列表")

                            # 如果返回空，尝试获取整个知识库的文档列表
                            if not docs:
                                iprint("[KB-API] parentDocGuid 过滤返回空，尝试获取整个知识库文档列表...")
                                result2 = client.query_repo(
                                    repo_id=repository_guid,
                                    page_size=100
                                )
                                if result2.get("returnCode") == 200:
                                    all_docs = result2.get("result", {}).get("data", [])
                                    iprint(f"[KB-API] 整个知识库文档数: {len(all_docs)}")
                                    # 本地过滤：只保留 parentDocGuid 匹配的文档
                                    for doc in all_docs:
                                        parent_guid = doc.get("parentDocGuid") or ""
                                        if parent_guid == doc_guid:
                                            child_guid = doc.get("docGuid")
                                            title = doc.get("docTitle") or doc.get("name") or ""
                                            if child_guid and title:
                                                child_pages.append({
                                                    "title": title.strip(),
                                                    "url": f"https://ku.baidu-int.com/d/{child_guid}"
                                                })
                                    iprint(f"[KB-API] 本地过滤后子页面数: {len(child_pages)}")
                            else:
                                # 使用 API 返回的结果（字段名兼容 docTitle 和 name）
                                for doc in docs:
                                    child_guid = doc.get("docGuid")
                                    title = doc.get("docTitle") or doc.get("name") or ""
                                    if child_guid and title:
                                        child_pages.append({
                                            "title": title.strip(),
                                            "url": f"https://ku.baidu-int.com/d/{child_guid}"
                                        })

                            iprint(f"[KB-API] 获取到 {len(child_pages)} 个子页面")
                            for p in child_pages[:5]:
                                iprint(f"  - {p['title']}: {p['url'][:50]}...")

                            # API 调用成功，直接返回结果（0 表示父文档下暂无子文档，不需要浏览器）
                            return child_pages
                        else:
                            error_msg = result.get("returnMessage") or str(result)
                            iprint(f"[KB-API] 获取子页面失败: {error_msg}")
                    else:
                        iprint(f"[KB-API] 缺少 repository_guid={repository_guid} 或 doc_guid={doc_guid}，fallback 到浏览器模式")
            except Exception as e:
                import traceback
                iprint(f"[KB-API] 获取子页面异常: {e}\n{traceback.format_exc()}")

        # 2. API 失败，使用浏览器方式
        if not self.page:
            iprint("[KB] 启动浏览器以获取子页面列表...")
            if not await self.ensure_browser():
                return []

        try:
            # 导航到页面
            if not await self._navigate_to(page_url):
                iprint("[KB] 导航失败，无法获取子页面")
                return []

            # 等待页面加载
            await asyncio.sleep(1.0)

            # 尝试从侧边栏获取子文档列表
            # 知识库侧边栏通常包含文档树结构
            child_pages = []

            # 方法1: 查找侧边栏中的文档链接
            try:
                # 知识库侧边栏选择器（可能需要根据实际页面调整）
                sidebar_selectors = [
                    '.tree-node-title a',
                    '.doc-tree-item a',
                    '[class*="sidebar"] a[href*="/d/"]',
                    '[class*="tree"] a[href*="/d/"]',
                ]

                for selector in sidebar_selectors:
                    try:
                        links = await self.page.locator(selector).all()
                        for link in links:
                            try:
                                title = await link.inner_text()
                                href = await link.get_attribute('href')
                                if title and href and '/d/' in href:
                                    # 构建完整 URL
                                    if href.startswith('/'):
                                        href = 'https://ku.baidu-int.com' + href
                                    child_pages.append({
                                        "title": title.strip(),
                                        "url": href
                                    })
                            except:
                                continue
                        if child_pages:
                            break
                    except:
                        continue
            except Exception as e:
                iprint(f"[KB] 获取子页面列表异常: {e}")

            iprint(f"[KB] 获取到 {len(child_pages)} 个子页面")
            for p in child_pages[:5]:
                iprint(f"  - {p['title']}: {p['url'][:50]}...")

            return child_pages

        except Exception as e:
            iprint(f"[KB] get_child_pages 异常: {e}")
            return []

    async def close(self):
        """关闭浏览器连接（保留 Chrome 进程以复用登录态）"""
        if self.browser_mgr:
            await self.browser_mgr.close(keep_browser=True)
        self.page = None
        iprint("[KB] 连接已关闭（Chrome 进程保持运行）")

    # ======================== 私有方法 ========================

    @staticmethod
    def _is_same_page(url1: str, url2: str) -> bool:
        """判断两个 URL 是否指向同一个知识库页面

        ku.baidu-int.com URL 格式: https://ku.baidu-int.com/d/xxxxx
        忽略 hash、query 参数、尾部斜杠等差异
        """
        from urllib.parse import urlparse
        p1 = urlparse(url1.strip())
        p2 = urlparse(url2.strip())
        # 比较 path（去除尾部斜杠）
        path1 = p1.path.rstrip("/")
        path2 = p2.path.rstrip("/")
        return p1.netloc == p2.netloc and path1 == path2

    async def _navigate_to(self, url: str) -> bool:
        """导航到指定 URL 并等待加载，含登录重定向检测"""
        try:
            timeout_ms = self.timeout["page_load"] * 1000
            await self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)

            # 等待可能的异步重定向（JS 检测未登录后跳转）
            await asyncio.sleep(1.5)

            # 持续监测 URL 变化（检测异步重定向到登录页）
            login_indicators = ["uuap.baidu.com", "login", "passport", "sso", "cas/"]
            for _ in range(6):  # 最多等待 3 秒检测重定向
                current_url = self.page.url.lower()
                if any(ind in current_url for ind in login_indicators):
                    iprint("[KB] 检测到登录重定向，请在浏览器窗口手动完成登录...")
                    iprint(f"[KB] 当前 URL: {self.page.url}")
                    # 等待用户手动登录（最多60秒）
                    for i in range(60):
                        await asyncio.sleep(1)
                        new_url = self.page.url.lower()
                        if not any(ind in new_url for ind in login_indicators):
                            iprint(f"[KB] 登录成功，当前页面: {self.page.url}")
                            await asyncio.sleep(1)  # 等待登录后页面加载
                            return True
                    iprint("[KB] 等待登录超时（60秒），请确保已登录后重试")
                    await self._save_debug_screenshot("login_timeout")
                    return False
                await asyncio.sleep(0.5)

            # 等待关键UI元素出现（Header或侧边栏），确保页面已加载
            try:
                await self.page.wait_for_selector(
                    "[class*='Header'], [class*='Sidebar'], .knowledge-header, nav",
                    timeout=5000,
                    state="visible"
                )
            except Exception:
                # 如果关键元素没找到，等待一小段时间让JS执行
                await asyncio.sleep(0.5)

            return True
        except Exception as e:
            iprint(f"[KB] 导航失败: {e}")
            await self._save_debug_screenshot("navigate_failed")
            return False

    async def _click_add_new_doc(self) -> bool:
        """创建新文档

        策略优先级：
        1. 点击顶部 Header 的 "新建" 按钮（新版本 UI）
        2. 在侧边栏 hover 节点 → 点击 '+' → 选择 '新建文档'（旧版本 UI）
        """
        try:
            # 策略1: 点击顶部 Header 的 "新建" 按钮
            iprint("[KB] 尝试点击顶部 '新建' 按钮...")
            header_selectors = [
                "[class*='Header'] button:has-text('新建')",
                "[class*='createButton']",
                "button:has-text('新建')",
                ".Header_createButton__ekbUA",
                "[class*='Header'] [class*='create']",
            ]
            for sel in header_selectors:
                try:
                    btn = await self.page.wait_for_selector(sel, timeout=3000, state="visible")
                    if btn:
                        text = (await btn.text_content() or "").strip()
                        iprint(f"[KB] 找到顶部新建按钮: '{text}' ({sel})")
                        await btn.click()
                        # 点击后应该弹出下拉菜单，选择 "新建文档"
                        if await self._click_new_doc_option():
                            return True
                        # 如果菜单选择失败，检查 URL 是否已变化（直接跳转到新页面）
                        iprint("[KB] 菜单选择失败，检查是否已跳转到新页面...")
                        new_url = self.page.url
                        if not self._is_same_page(new_url, self._current_parent_url or ""):
                            iprint(f"[KB] URL 已变化，新建成功: {new_url}")
                            return True
                        iprint(f"[KB] URL 未变化，新建按钮可能无效，尝试下一个选择器")
                except Exception:
                    continue

            # 策略2: 在侧边栏中 hover 当前页面节点 → 点击 '+' → 选择 '新建文档'
            iprint("[KB] 顶部未找到新建按钮，尝试侧边栏方式...")
            iprint("[KB] 在侧边栏中查找父节点并 hover...")

            # 找到侧边栏中当前页面对应的节点（通常是选中/高亮状态）
            sidebar_found = False
            node_selectors = self.sel["sidebar_node"].split(", ")

            for sel in node_selectors:
                sel = sel.strip()
                try:
                    nodes = await self.page.query_selector_all(sel)
                    if not nodes:
                        continue
                    iprint(f"[KB] 找到 {len(nodes)} 个侧边栏节点 ({sel})")

                    # 优先找选中/激活的节点，否则取第一个可见节点
                    target_node = None
                    for node in nodes:
                        if not await node.is_visible():
                            continue
                        # 检查是否是选中状态
                        cls = await node.evaluate("el => el.closest('.tree-node-selected, .tree-node-active, [class*=\"selected\"], [class*=\"active\"]') ? 'selected' : ''")
                        if cls == "selected":
                            target_node = node
                            iprint("[KB] 找到选中态节点")
                            break
                    # 没有选中态，取最后一个可见节点
                    if not target_node:
                        for node in reversed(nodes):
                            if await node.is_visible():
                                target_node = node
                                break

                    if not target_node:
                        continue

                    sidebar_found = True
                    text = (await target_node.text_content() or "").strip()[:30]
                    iprint(f"[KB] hover 节点: '{text}'")
                    await target_node.hover()

                    # hover 后查找出现的 '+' 按钮
                    if await self._click_plus_button():
                        # '+' 已点击，弹出菜单 → 点击 "新建文档"
                        return await self._click_new_doc_option()

                    # 没找到 + 按钮，尝试 hover 其他节点
                    iprint("[KB] hover 后未出现 + 按钮，尝试其他节点...")
                    for node in nodes:
                        if node == target_node or not await node.is_visible():
                            continue
                        text2 = (await node.text_content() or "").strip()[:30]
                        iprint(f"[KB] hover 其他节点: '{text2}'")
                        await node.hover()
                        if await self._click_plus_button():
                            return await self._click_new_doc_option()

                except Exception as e:
                    dprint(f"[KB] 选择器 {sel} 异常: {e}")
                    continue

            if not sidebar_found:
                iprint("[KB] 未找到任何侧边栏节点")

            # 全部失败，dump 调试信息
            iprint("[KB] 未能通过侧边栏 hover 找到 + 按钮，dump 调试信息...")
            await self._dump_sidebar_debug()
            return False

        except Exception as e:
            iprint(f"[KB] 点击新建文档异常: {e}")
            await self._save_debug_screenshot("add_new_doc_exception")
            return False

    async def _click_plus_button(self) -> bool:
        """在 hover 后查找并点击 '+' 按钮"""
        # 截图显示 + 按钮在节点右侧，hover 时出现
        plus_selectors = [
            # 通用的 + / add 按钮（在 tree-node 附近）
            ".tree-node-content:hover .add-icon",
            "[class*='tree-node'] [class*='add']",
            ".tree-node-actions button",
            ".tree-node-content + button",
            # 通过 SVG/icon 查找 +
            "[class*='tree'] [class*='plus']",
            "[class*='tree'] [class*='icon-add']",
            "[class*='catalog'] [class*='add']",
        ]
        # 合并配置中的选择器
        config_selectors = self.sel["add_button"].split(", ")
        all_selectors = plus_selectors + [s.strip() for s in config_selectors]

        for sel in all_selectors:
            try:
                btn = await self.page.wait_for_selector(sel, timeout=1500, state="visible")
                if btn:
                    iprint(f"[KB] 找到 + 按钮: {sel}")
                    await btn.click()
                    return True
            except Exception:
                continue

        # JS fallback: 查找 hover 态节点附近的 + 按钮
        try:
            clicked = await self.page.evaluate("""
                () => {
                    // 查找所有可见的小按钮/图标（hover 后出现的）
                    const candidates = document.querySelectorAll(
                        '[class*="tree"] button, [class*="tree"] [role="button"], ' +
                        '[class*="catalog"] button, [class*="node"] button, ' +
                        'svg[class*="add"], svg[class*="plus"], ' +
                        '[class*="action"] button, [class*="icon-add"]'
                    );
                    for (const el of candidates) {
                        const rect = el.getBoundingClientRect();
                        if (rect.width > 0 && rect.width < 40 && rect.height > 0 && rect.height < 40) {
                            const text = (el.textContent || '').trim();
                            const title = el.getAttribute('title') || '';
                            const ariaLabel = el.getAttribute('aria-label') || '';
                            // + 按钮通常文本为空或 +，尺寸很小
                            if (text === '+' || text === '' || title.includes('新建') ||
                                title.includes('添加') || ariaLabel.includes('add')) {
                                el.click();
                                return 'clicked: ' + (title || text || el.className.substring(0, 50));
                            }
                        }
                    }
                    return null;
                }
            """)
            if clicked:
                iprint(f"[KB] JS 找到并点击了 + 按钮: {clicked}")
                return True
        except Exception:
            pass

        return False

    async def _check_edit_mode(self) -> bool:
        """检查是否已处于编辑模式（新版 UI 创建后直接可编辑）"""
        try:
            # 检查是否存在可编辑的标题和内容区域
            title_editable = await self.page.query_selector(
                "[class*='DocTitle'][contenteditable='true'], "
                "[class*='title'][contenteditable='true']"
            )
            content_editable = await self.page.query_selector(
                "[class*='editor'][contenteditable='true'], "
                ".mp-editor-container[contenteditable='true']"
            )

            if title_editable and content_editable:
                iprint("[KB] 已处于编辑模式（新版 UI）")
                return True
            return False
        except Exception:
            return False

    async def _click_edit_button(self) -> bool:
        """在新文档页面右上角点击 '编辑' 按钮进入编辑模式"""
        edit_selectors = [
            "button:has-text('编辑')",
            "[class*='edit-btn']",
            "[class*='header'] button:has-text('编辑')",
            "a:has-text('编辑')",
        ]
        for sel in edit_selectors:
            try:
                btn = await self.page.wait_for_selector(sel, timeout=5000, state="visible")
                if btn:
                    text = (await btn.text_content() or "").strip()
                    iprint(f"[KB] 找到编辑按钮: '{text}' ({sel})")
                    await btn.click()
                    return True
            except Exception:
                continue

        # JS fallback
        try:
            clicked = await self.page.evaluate("""
                () => {
                    const btns = document.querySelectorAll('button, a, [role="button"]');
                    for (const btn of btns) {
                        const text = (btn.textContent || '').trim();
                        if (text === '编辑' && btn.offsetWidth > 0) {
                            btn.click();
                            return true;
                        }
                    }
                    return false;
                }
            """)
            if clicked:
                iprint("[KB] JS 点击了编辑按钮")
                return True
        except Exception:
            pass

        iprint("[KB] 未找到编辑按钮")
        await self._save_debug_screenshot("edit_button_not_found")
        await self._dump_editor_debug("edit_button")
        return False

    async def _click_new_doc_option(self) -> bool:
        """在弹出的菜单/下拉框中点击 '文档' 选项"""
        try:
            timeout_ms = self.timeout["selector"] * 1000

            # 第一轮：新版 UI 使用 brick-menu
            brick_selectors = [
                ".brick-menu-item:has-text('文档')",
                "li.brick-menu-item:has-text('文档')",
                "[class*='brick-menu-item']:has-text('文档')",
                ".brick-menu-item-content:has-text('文档')",
            ]
            for sel in brick_selectors:
                try:
                    option = await self.page.wait_for_selector(sel, timeout=timeout_ms, state="visible")
                    if option:
                        iprint(f"[KB] 找到文档选项: {sel}")
                        await option.click()
                        iprint("[KB] 已点击 '文档'")
                        return True
                except Exception:
                    continue

            # 第二轮：使用配置的选择器
            new_doc_selectors = self.sel["new_doc_option"].split(", ")
            for sel in new_doc_selectors:
                sel = sel.strip()
                try:
                    option = await self.page.wait_for_selector(sel, timeout=timeout_ms, state="visible")
                    if option:
                        await option.click()
                        iprint("[KB] 已点击 '新建文档'（配置选择器）")
                        return True
                except Exception:
                    continue

            # 第三轮：搜索常见下拉菜单/弹出框结构
            dropdown_selectors = [
                "[role='menuitem']",
                "[role='option']",
                "[class*='menu-item']",
                "li",
            ]
            for sel in dropdown_selectors:
                try:
                    items = await self.page.query_selector_all(sel)
                    for item in items:
                        if not await item.is_visible():
                            continue
                        text = (await item.text_content() or "").strip()
                        # 只匹配精确的"文档"，避免误点其他选项
                        if text == "文档":
                            await item.click()
                            iprint(f"[KB] 已点击 '{text}'（{sel}）")
                            return True
                except Exception:
                    continue

            iprint("[KB] 未找到 '文档' 菜单项")
            await self._save_debug_screenshot("new_doc_option_not_found")
            return False

        except Exception as e:
            iprint(f"[KB] 点击新建文档选项异常: {e}")
            return False

    async def _fill_title(self, title: str) -> bool:
        """填写文档标题

        ku.baidu-int.com 使用自定义 mp-editor 组件。
        进入编辑模式后，标题通常是页面顶部的 h1 或带 placeholder 的可编辑区域。

        优化：使用更短的超时（500ms），按优先级排序选择器，快速失败重试。
        """
        try:
            # 按优先级排序的选择器列表（高频匹配的放前面）
            # 使用 500ms 超时快速尝试，避免长时间等待
            prioritized_selectors = [
                # 最常见的标题编辑器（优先级最高）
                "h1[contenteditable='true']",
                "[class*='title'][contenteditable='true']",
                ".mp-title [contenteditable]",
                ".mp-title-editor [contenteditable]",
                # 次常见
                "[data-placeholder*='标题']",
                "h1[contenteditable]",
                ".doc-title [contenteditable]",
                ".title-input",
                "[class*='title'] [contenteditable='true']",
                # 新文档默认标题
                "h1:has-text('未命名')",
            ]
            config_selectors = self.sel["title_input"].split(", ")
            # 配置的选择器放在最前面
            all_selectors = [s.strip() for s in config_selectors if s.strip()] + prioritized_selectors

            # 快速尝试每个选择器（500ms 超时）
            for sel in all_selectors:
                try:
                    el = await self.page.wait_for_selector(sel, timeout=500, state="visible")
                    if el:
                        iprint(f"[KB] 找到标题元素: {sel}")
                        await el.click()
                        # 清除默认内容（如 "未命名文档"）
                        await self.page.keyboard.press("Control+a")
                        # 输入标题（加快输入速度）
                        await self.page.keyboard.type(title, delay=10)
                        # 按 Enter 进入正文
                        await self.page.keyboard.press("Enter")
                        iprint(f"[KB] 标题已填写: {title}")
                        return True
                except Exception:
                    continue

            # JS fallback: 查找页面上最靠上且最小的可编辑元素作为标题
            # 标题特征：y 值最小、宽度较小、在页面顶部区域
            try:
                found = await self.page.evaluate("""
                    () => {
                        // 查找所有 contenteditable 的元素
                        const editables = document.querySelectorAll('[contenteditable="true"]');
                        let candidates = [];
                        for (const el of editables) {
                            const rect = el.getBoundingClientRect();
                            // 收集顶部区域 (y < 250) 的可编辑元素
                            if (rect.y >= 0 && rect.y < 250 && rect.height > 10 && rect.width > 30) {
                                // 检查是否是标题：包含 title 类名，或者是第一个靠上的元素
                                const isTitleClass = /title/i.test(el.className);
                                const isSmallWidth = rect.width < 300;
                                candidates.push({
                                    el: el,
                                    y: rect.y,
                                    width: rect.width,
                                    score: (isTitleClass ? 100 : 0) + (isSmallWidth ? 50 : 0) - rect.y / 10
                                });
                            }
                        }
                        // 按 score 降序排列，选择得分最高的
                        candidates.sort((a, b) => b.score - a.score);
                        if (candidates.length > 0) {
                            const el = candidates[0].el;
                            el.focus();
                            el.click();
                            return {tag: el.tagName, cls: el.className.substring(0, 100), y: candidates[0].y, width: candidates[0].width};
                        }
                        return null;
                    }
                """)
                if found:
                    iprint(f"[KB] JS 找到标题区域: {found}")
                    await self.page.keyboard.press("Control+a")
                    await self.page.keyboard.type(title, delay=10)
                    await self.page.keyboard.press("Enter")
                    iprint(f"[KB] 标题已填写: {title}")
                    return True
            except Exception as e:
                dprint(f"[KB] JS 标题 fallback 失败: {e}")

            iprint("[KB] 未找到标题输入框")
            await self._dump_editor_debug("title")
            return False

        except Exception as e:
            iprint(f"[KB] 填写标题异常: {e}")
            return False

    async def _fill_content(self, content: str, clear_first: bool = False) -> bool:
        """填写文档内容

        使用多种策略依次尝试，每种策略都会验证结果。
        优化：使用更短的超时（500ms）快速找到编辑器。
        """
        try:
            # 按优先级排序的编辑器选择器（高频匹配放前面）
            prioritized_selectors = [
                # ku.baidu-int.com 最常见的编辑器
                ".mp-editor-container[contenteditable='true']",
                "[class*='editor'][contenteditable='true']",
                ".ProseMirror",
                ".ql-editor",
                # 通用选择器
                ".doc-content [contenteditable]",
                "[contenteditable='true'][class*='editor']",
            ]
            config_selectors = self.sel["content_editor"].split(", ")
            # 合并配置选择器（去重）
            all_selectors = list(dict.fromkeys([s.strip() for s in config_selectors] + prioritized_selectors))

            editor = None
            # 使用 500ms 超时快速尝试每个选择器
            # 注意：使用 state="attached" 而非 "visible"，因为编辑器可能被覆盖层（如 mp-card-add-first）遮挡
            for sel in all_selectors:
                try:
                    el = await self.page.wait_for_selector(sel, timeout=500, state="attached")
                    if el:
                        # 额外检查元素是否在视口内且有高度
                        is_displayed = await el.evaluate("el => { const r = el.getBoundingClientRect(); return r.height > 0; }")
                        if is_displayed:
                            editor = el
                            iprint(f"[KB] 找到编辑器: {sel}")
                            break
                except Exception:
                    continue

            if not editor:
                # JS fallback: 直接查找内容编辑器
                iprint("[KB] 选择器未找到编辑器，尝试 JS fallback...")
                try:
                    editor_handle = await self.page.evaluate_handle("""
                        () => {
                            // 查找 mp-editor-container 或包含 editor 类名的可编辑元素
                            const selectors = [
                                '.mp-editor-container[contenteditable="true"]',
                                '[class*="editor"][contenteditable="true"]',
                                '[contenteditable="true"][role="textbox"]'
                            ];
                            for (const sel of selectors) {
                                const el = document.querySelector(sel);
                                if (el) {
                                    const rect = el.getBoundingClientRect();
                                    if (rect.height > 100) {  // 内容编辑器高度较大
                                        return el;
                                    }
                                }
                            }
                            return null;
                        }
                    """)
                    if editor_handle:
                        editor = editor_handle.as_element()
                        if editor:
                            iprint("[KB] JS fallback 找到编辑器")
                except Exception as e:
                    dprint(f"[KB] JS fallback 失败: {e}")

            if not editor:
                iprint("[KB] 未找到内容编辑器")
                await self._dump_editor_debug("content")
                return False

            # 点击编辑器获取焦点
            iprint("[KB] 点击编辑器获取焦点...")
            await editor.click()

            if clear_first:
                await self.page.keyboard.press("Control+a")
                await self.page.keyboard.press("Delete")

            # 策略1: clipboard 粘贴（触发 Markdown 转换弹窗，适合 Markdown 内容）
            iprint("[KB] 尝试策略1: clipboard 粘贴...")
            try:
                # 使用 clipboard API 写入并粘贴
                await self.page.evaluate(f"""
                    async () => {{
                        await navigator.clipboard.writeText({json.dumps(content)});
                    }}
                """)
                await self.page.keyboard.press("Control+v")

                # 检查是否出现 Markdown 转换弹窗（使用短超时快速处理）
                markdown_modal = await self.page.query_selector(".mp-modal:visible, [class*='modal']:visible")
                if markdown_modal:
                    modal_text = await markdown_modal.text_content()
                    if "Markdown" in (modal_text or "") or "转换" in (modal_text or ""):
                        iprint("[KB] 检测到 Markdown 转换弹窗，确认转换...")

                        # 使用键盘操作确认 Markdown 转换（比点击更可靠）
                        # Tab 切换到确认按钮，Enter 确认
                        await self.page.keyboard.press("Tab")
                        await asyncio.sleep(0.2)
                        await self.page.keyboard.press("Enter")
                        iprint("[KB] 已按 Tab + Enter 确认 Markdown 转换")
                        await asyncio.sleep(0.5)  # 等待转换完成

                # 验证内容是否填入（即使弹窗确认失败也检查）
                new_content = await editor.evaluate("el => el.innerText || el.textContent")
                if new_content and len(new_content.strip()) > 10:
                    iprint(f"[KB] 内容已通过 clipboard 填入 (长度: {len(new_content)})")
                    return True
            except Exception as e:
                iprint(f"[KB] 策略1失败: {e}")

            # 策略2: 使用 Playwright 的 fill 方法
            iprint("[KB] 尝试策略2: Playwright fill...")
            try:
                await editor.fill("")
                await editor.fill(content)

                new_content = await editor.evaluate("el => el.innerText || el.textContent")
                if new_content and len(new_content.strip()) > 10:
                    iprint(f"[KB] 内容已通过 fill 填入 (长度: {len(new_content)})")
                    return True
            except Exception as e:
                iprint(f"[KB] 策略2失败: {e}")

            # 策略3: keyboard type（最慢但最可靠）
            iprint("[KB] 尝试策略3: keyboard type...")
            try:
                # 确保焦点在编辑器上
                await editor.click()

                # 截断大内容
                type_content = content[:5000] if len(content) > 5000 else content
                await self.page.keyboard.type(type_content, delay=2)

                new_content = await editor.evaluate("el => el.innerText || el.textContent")
                if new_content and len(new_content.strip()) > 10:
                    iprint(f"[KB] 内容已通过 keyboard type 填入 (长度: {len(new_content)})")
                    return True
            except Exception as e:
                iprint(f"[KB] 策略3失败: {e}")

            # 全部失败，保存调试截图
            iprint("[KB] 所有填入策略均失败，保存调试信息")
            await self._save_debug_screenshot("fill_content_all_failed")
            return False

        except Exception as e:
            iprint(f"[KB] 填写内容异常: {e}")
            return False

    async def _click_publish(self) -> bool:
        """点击"发布"按钮保存内容

        新建页面：点击"发布"按钮
        已有页面编辑：点击"更新"按钮
        """
        try:
            # 查找发布/更新按钮
            publish_selectors = [
                "button:has-text('发布')",
                "button:has-text('更新')",
                "[class*='publishBtn']",
                "[class*='DocToolbar'] button:has-text('发布')",
                "[class*='DocToolbar'] button:has-text('更新')",
            ]

            for sel in publish_selectors:
                try:
                    btn = await self.page.wait_for_selector(sel, timeout=3000, state="visible")
                    if btn:
                        text = (await btn.text_content() or "").strip()
                        iprint(f"[KB] 找到按钮: '{text}' ({sel})")

                        # 尝试多种点击方式
                        clicked = False

                        # 方式1: 普通点击
                        try:
                            await btn.click(timeout=2000)
                            clicked = True
                        except Exception as e1:
                            dprint(f"[KB] 普通点击失败: {e1}")
                            # 方式2: 强制点击（绕过遮挡检测）
                            try:
                                await btn.click(force=True, timeout=2000)
                                clicked = True
                            except Exception as e2:
                                dprint(f"[KB] 强制点击失败: {e2}")
                                # 方式3: JS 点击
                                try:
                                    await btn.evaluate("el => el.click()")
                                    clicked = True
                                except Exception as e3:
                                    dprint(f"[KB] JS点击失败: {e3}")

                        if clicked:
                            iprint(f"[KB] 已点击 '{text}'")
                            return True
                except Exception as e:
                    dprint(f"[KB] 选择器 {sel} 失败: {e}")
                    continue

            iprint("[KB] 未找到发布/更新按钮")
            return False

        except Exception as e:
            iprint(f"[KB] 点击发布按钮异常: {e}")
            return False

    async def _wait_for_auto_save(self):
        """等待自动保存完成（智能检测）"""
        # 策略：轮询检测页面保存状态，最多等待 auto_save_wait 秒
        max_wait = self.timeout["auto_save_wait"]
        poll_interval = 0.3

        for i in range(int(max_wait / poll_interval)):
            try:
                # 检测保存状态指示器
                save_indicators = [
                    "text=已保存",
                    "[class*='saved']",
                    "[class*='save-success']",
                    ".doc-save-status",
                ]
                for sel in save_indicators:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        iprint("[KB] 检测到自动保存完成")
                        await asyncio.sleep(0.3)  # 确保保存完成
                        return
            except Exception:
                pass
            await asyncio.sleep(poll_interval)

        iprint(f"[KB] 未检测到保存标志（等待了{max_wait}秒），继续...")

    async def _save_debug_screenshot(self, name: str):
        """保存调试截图"""
        try:
            os.makedirs(self._debug_dir, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self._debug_dir, f"{name}_{timestamp}.png")
            await self.page.screenshot(path=path, full_page=True)
            iprint(f"[KB] 调试截图已保存: {path}")
        except Exception as e:
            iprint(f"[KB] 保存截图失败: {e}")

    async def _dump_sidebar_debug(self):
        """Dump 侧边栏 DOM 结构，用于调试选择器。
        如果侧边栏找不到，回退为 dump 页面上所有可交互元素。
        """
        try:
            os.makedirs(self._debug_dir, exist_ok=True)
            await self._save_debug_screenshot("sidebar_debug")

            # 收集侧边栏中所有可点击元素的信息
            elements_info = await self.page.evaluate("""
                () => {
                    // 先尝试找侧边栏
                    const sidebar = document.querySelector(
                        '[class*="catalog"], [class*="sidebar"], [class*="tree"], nav'
                    );

                    let target = sidebar;
                    let scope = "sidebar";

                    // 侧边栏未找到，回退为全页面搜索
                    if (!target) {
                        target = document.body;
                        scope = "page-wide";
                    }

                    const elements = target.querySelectorAll(
                        'button, a, [role="button"], [role="menuitem"], ' +
                        '[class*="add"], [class*="new"], [class*="create"], ' +
                        '[onclick], [class*="btn"], [class*="action"]'
                    );
                    const result = [];
                    for (let i = 0; i < Math.min(elements.length, 300); i++) {
                        const el = elements[i];
                        const rect = el.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            result.push({
                                tag: el.tagName,
                                classes: el.className.toString().substring(0, 200),
                                text: (el.textContent || '').substring(0, 100).trim(),
                                role: el.getAttribute('role'),
                                ariaLabel: el.getAttribute('aria-label'),
                                href: el.getAttribute('href'),
                                title: el.getAttribute('title'),
                                rect: { x: Math.round(rect.x), y: Math.round(rect.y),
                                        w: Math.round(rect.width), h: Math.round(rect.height) }
                            });
                        }
                    }
                    return {
                        scope: scope,
                        current_url: window.location.href,
                        page_title: document.title,
                        count: result.length,
                        elements: result
                    };
                }
            """)

            dump_path = os.path.join(self._debug_dir, f"sidebar_elements_{int(time.time())}.json")
            with open(dump_path, "w", encoding="utf-8") as f:
                json.dump(elements_info, f, ensure_ascii=False, indent=2)
            scope = elements_info.get("scope", "unknown")
            count = elements_info.get("count", 0)
            iprint(f"[KB] DOM dump 已保存 ({scope}, {count} 个元素): {dump_path}")

        except Exception as e:
            iprint(f"[KB] dump 侧边栏失败: {e}")

    async def _dump_editor_debug(self, context: str):
        """Dump 编辑区 DOM 信息，用于调试选择器"""
        try:
            os.makedirs(self._debug_dir, exist_ok=True)
            await self._save_debug_screenshot(f"editor_debug_{context}")

            elements_info = await self.page.evaluate("""
                () => {
                    // 查找所有 contenteditable 元素和 input/textarea
                    const editables = document.querySelectorAll(
                        '[contenteditable], input, textarea, .ProseMirror, .ql-editor'
                    );
                    const result = [];
                    editables.forEach(el => {
                        const rect = el.getBoundingClientRect();
                        result.push({
                            tag: el.tagName,
                            classes: el.className.toString().substring(0, 200),
                            contentEditable: el.contentEditable,
                            placeholder: el.getAttribute('data-placeholder') || el.placeholder || '',
                            role: el.getAttribute('role'),
                            rect: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
                            textLength: (el.textContent || el.value || '').length
                        });
                    });
                    return result;
                }
            """)

            dump_path = os.path.join(self._debug_dir, f"editor_elements_{context}_{int(time.time())}.json")
            with open(dump_path, "w", encoding="utf-8") as f:
                json.dump(elements_info, f, ensure_ascii=False, indent=2)
            iprint(f"[KB] 编辑器 DOM dump 已保存: {dump_path}")

        except Exception as e:
            iprint(f"[KB] dump 编辑器失败: {e}")
