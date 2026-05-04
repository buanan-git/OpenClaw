#!/usr/bin/env python3
"""
LLM API 调用脚本 - 统一版
支持 DeepSeek、豆包、Kimi 等所有OpenAI兼容API
所有差异通过 config.json 配置，无需为每个平台单独编写代码
"""

import os
import json
import asyncio
import aiohttp
from pathlib import Path
from typing import Optional, Dict, Any, List, Union
import sys
from datetime import datetime
import re

# 添加当前目录到路径（config_loader 同目录）
sys.path.insert(0, str(Path(__file__).parent))
from config_loader import ConfigLoader

# 加载配置
config = ConfigLoader("llm_api")

# ==================== 配置辅助函数 ====================

def get_config_value(*keys, default=None):
    """
    通用配置获取函数，优先从 llm_chat 获取，回退到原有配置
    """
    # 优先从 llm_chat 获取
    llm_chat = config.config.get("llm_chat", {})
    for key in keys:
        if key in llm_chat:
            return llm_chat[key]
    
    # 回退到原有配置路径
    if len(keys) == 1 and keys[0] == "timeout":
        # 尝试从平台配置获取
        pass
    elif len(keys) == 1 and keys[0] == "temperature":
        pass
    
    return default

# ==================== UnifiedAPIClient 类 ====================

class UnifiedAPIClient:
    """
    统一API客户端 - 支持所有OpenAI兼容的LLM API
    所有差异通过配置管理，无需子类化
    """

    def __init__(self, platform: str):
        self.platform = platform
        # 强制重新加载配置，确保获取最新的 API Key
        # （用户可能在运行时通过 Web UI 保存了新的 API Key）
        ConfigLoader.clear_cache()
        _loader = ConfigLoader("llm_api")
        self.platform_config = _loader.get_platform_config(platform)
        self.api_config = self.platform_config.get("api_config", {})

        # 基础配置
        self.base_url = self.api_config.get("base_url", "").rstrip('/')
        self.api_key = self.api_config.get("api_key", "")
        self.model = self.api_config.get("model", "")
        self.last_error = None  # 最近一次错误信息，供调用方读取

        # 调试：打印配置加载情况
        import config_loader as _cl_dbg
        print(f"[{self.platform} API] ========== UnifiedAPIClient.__init__ ==========", flush=True)
        print(f"[{self.platform} API] config_loader 模块ID: {_cl_dbg.ConfigLoader._module_id}", flush=True)
        print(f"[{self.platform} API] 配置文件路径: {_loader.config_file}", flush=True)
        print(f"[{self.platform} API] 项目根目录: {_loader.project_root}", flush=True)
        print(f"[{self.platform} API] platform_config: {self.platform_config}", flush=True)
        print(f"[{self.platform} API] api_config: {self.api_config}", flush=True)
        print(f"[{self.platform} API] API Key: {self.api_key if self.api_key else '(未配置)'}", flush=True)
        
        # API调用配置 - 优先使用 llm_chat 的全局配置，再使用平台特定配置
        self.timeout = (
            get_config_value("timeout") or 
            self.api_config.get("timeout", 300)
        )
        self.max_tokens = (
            get_config_value("max_tokens") or 
            self.api_config.get("max_tokens", 4000)
        )
        self.temperature = (
            get_config_value("temperature") or 
            self.api_config.get("temperature", 0.7)
        )
        
        # ===== 平台差异配置 =====
        # API端点路径（如 /chat/completions, /v1/chat/completions, /chat）
        self.api_endpoint = self.api_config.get("api_endpoint", "/chat/completions")
        
        # 完整URL
        self.api_url = f"{self.base_url}{self.api_endpoint}"
        
        # 响应内容提取路径（点号分隔，如 "choices.0.message.content"）
        self.response_path = self.api_config.get("response_path", "choices.0.message.content")
        
        # 请求格式适配
        self.request_format = self.api_config.get("request_format", "openai")  # openai 或 custom
        
        # 自定义请求模板（如果request_format为custom）
        self.request_template = self.api_config.get("request_template", {})
        
        # 自定义响应解析函数（可选）
        self.response_parser = self.api_config.get("response_parser")
        
        # 额外请求头
        self.extra_headers = self.api_config.get("extra_headers", {})
        
        # 会话管理
        self.session = None
        
        self._log(f"客户端初始化: {self.api_url}, 模型: {self.model}")
        self._log(f"响应路径: {self.response_path}")

    def _make_session(self, use_proxy: bool = False):
        """创建 aiohttp 会话，支持代理配置

        连接策略：优先直连，直连失败后降级尝试代理
        代理优先级: 环境变量 LLM_SOCKS_PROXY > config.json network.socks_proxy
        用法: export LLM_SOCKS_PROXY=socks5://host:port
        或在 config.json 中配置 network.socks_proxy
        """
        if use_proxy:
            proxy_url = self._get_proxy_url()
            if proxy_url:
                self._log(f"使用代理: {proxy_url}")
                try:
                    from aiohttp_socks import ProxyConnector
                    connector = ProxyConnector.from_url(proxy_url)
                    return aiohttp.ClientSession(connector=connector)
                except ImportError:
                    self._log("aiohttp_socks 未安装，无法使用代理", "WARNING")
                    return aiohttp.ClientSession()
            else:
                self._log("未配置代理，使用直连")
                return aiohttp.ClientSession()
        else:
            # 默认直连
            return aiohttp.ClientSession()

    def _get_proxy_url(self) -> str:
        """获取代理URL"""
        proxy_url = os.environ.get("LLM_SOCKS_PROXY")
        if not proxy_url:
            network_cfg = config.config.get("network", {})
            proxy_url = network_cfg.get("socks_proxy", "")
        if proxy_url:
            proxy_url = proxy_url.replace("socks5h://", "socks5://")
        return proxy_url

    async def _try_direct_connection(self) -> bool:
        """测试直连是否可用"""
        try:
            # 简单的健康检查请求
            async with self.session.get(f"{self.base_url}/v1/models", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # 检查是否是有效的响应
                    if data and isinstance(data, dict) and data.get("data"):
                        self._log("直连成功")
                        return True
            return False
        except Exception as e:
            self._log(f"直连失败: {e}")
            return False

    async def __aenter__(self):
        self.session = self._make_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _log(self, message: str, level: str = "INFO"):
        """统一日志输出"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{self.platform} API] {message}", flush=True)
    
    async def check_api_available(self) -> bool:
        """
        检查API是否可用（API密钥是否配置正确）
        """
        if not self.api_key:
            self._log("API密钥未配置", "WARNING")
            return False
        
        if self.api_key.startswith("your-") or "your" in self.api_key.lower():
            self._log(f"API密钥为默认值，请修改: {self.api_key[:10]}...", "WARNING")
            return False
        
        if not self.base_url:
            self._log("API基础地址未配置", "WARNING")
            return False
        
        self._log(f"API配置检查通过: {self.api_url}")
        return True
    
    def _build_request_payload(self, messages: List[Dict[str, str]], temperature: float = None) -> Dict:
        """
        根据配置构建请求载荷
        """
        if self.request_format == "openai":
            # OpenAI 标准格式
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature or self.temperature,
                "max_tokens": self.max_tokens,
                "stream": False
            }
            # 如果配置了 response_format，添加到payload
            resp_fmt = self.api_config.get("response_format")
            if resp_fmt:
                payload["response_format"] = {"type": resp_fmt}
            return payload
        elif self.request_format == "anthropic-messages":
            # Anthropic Messages API 格式
            # system 消息提取为顶层参数，其余保留在 messages 中
            system_text = ""
            non_system_msgs = []
            for msg in messages:
                if msg.get("role") == "system":
                    system_text += msg.get("content", "")
                else:
                    non_system_msgs.append(msg)
            payload = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": temperature or self.temperature,
                "messages": non_system_msgs,
            }
            if system_text:
                payload["system"] = system_text
            # 如果配置了 response_format，添加到payload
            resp_fmt = self.api_config.get("response_format")
            if resp_fmt:
                payload["response_format"] = {"type": resp_fmt}
            return payload
        elif self.request_format == "custom" and self.request_template:
            # 自定义格式 - 使用模板并替换变量
            template_str = json.dumps(self.request_template)
            # 替换模板变量
            template_str = template_str.replace("${model}", self.model)
            template_str = template_str.replace("${temperature}", str(temperature or self.temperature))
            template_str = template_str.replace("${max_tokens}", str(self.max_tokens))
            
            # 处理消息（需要特殊处理，因为消息是列表）
            import copy
            payload = copy.deepcopy(self.request_template)
            
            # 递归替换消息中的占位符
            def replace_placeholders(obj):
                if isinstance(obj, dict):
                    for key, value in obj.items():
                        if isinstance(value, str) and "${messages}" in value:
                            obj[key] = messages
                        elif isinstance(value, (dict, list)):
                            replace_placeholders(value)
                elif isinstance(obj, list):
                    for i, item in enumerate(obj):
                        if isinstance(item, str) and "${messages}" in item:
                            obj[i] = messages
                        elif isinstance(item, (dict, list)):
                            replace_placeholders(item)
            
            replace_placeholders(payload)
            return payload
        else:
            # 默认使用OpenAI格式
            return {
                "model": self.model,
                "messages": messages,
                "temperature": temperature or self.temperature,
                "max_tokens": self.max_tokens
            }
    
    def _extract_content_from_response(self, response_data: Dict) -> Optional[str]:
        """
        根据配置的响应路径从响应中提取内容
        支持点号路径，如 "choices.0.message.content"
        """
        if self.response_parser:
            # 如果有自定义解析器，使用eval执行（注意安全）
            try:
                # 限制eval的环境，只允许基本的操作
                safe_dict = {
                    'data': response_data,
                    'json': json,
                    'str': str,
                    'dict': dict,
                    'list': list
                }
                result = eval(self.response_parser, {"__builtins__": {}}, safe_dict)
                if result:
                    return str(result)
            except Exception as e:
                self._log(f"自定义解析器执行失败: {e}", "WARNING")
        
        # 使用点号路径提取
        if not self.response_path:
            # 如果没有配置响应路径，尝试常见的格式
            if isinstance(response_data, dict):
                if "response" in response_data:
                    return response_data["response"]
                elif "content" in response_data:
                    return response_data["content"]
                elif "text" in response_data:
                    return response_data["text"]
                elif "choices" in response_data and len(response_data["choices"]) > 0:
                    choice = response_data["choices"][0]
                    if isinstance(choice, dict):
                        if "message" in choice and "content" in choice["message"]:
                            return choice["message"]["content"]
                        elif "text" in choice:
                            return choice["text"]
            return None
        
        # 按点号路径提取
        try:
            parts = self.response_path.split('.')
            value = response_data
            for part in parts:
                if part.isdigit():
                    # 数字索引
                    idx = int(part)
                    if isinstance(value, list) and idx < len(value):
                        value = value[idx]
                    else:
                        return None
                else:
                    # 字典键
                    if isinstance(value, dict) and part in value:
                        value = value[part]
                    else:
                        return None
            return str(value) if value is not None else None
        except Exception as e:
            self._log(f"响应提取失败: {e}", "ERROR")
            return None
    
    async def call_api(self, messages: List[Dict[str, str]], temperature: float = None) -> Optional[str]:
        """
        调用API - 统一方法
        连接策略：优先直连，直连失败（网络错误）后降级尝试代理
        """
        # 构建请求头
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        # 添加额外请求头
        headers.update(self.extra_headers)

        # 构建请求载荷
        payload = self._build_request_payload(messages, temperature)

        self._log(f"发送请求到 {self.api_url}")
        self._log(f"消息数: {len(messages)}, 模型: {self.model}")

        # 调试模式下打印请求摘要
        if config.debug:
            self._log(f"请求头: { {k:v[:20] + '...' if k=='Authorization' else v for k,v in headers.items()} }")
            self._log(f"请求载荷摘要: {json.dumps(payload, ensure_ascii=False)[:200]}...")

        async def do_request(use_proxy: bool = False) -> tuple:
            """执行请求，返回 (content, error_type)"""
            if self.session:
                await self.session.close()
            self.session = self._make_session(use_proxy=use_proxy)

            try:
                async with self.session.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                    ssl=False
                ) as response:

                    # 读取响应
                    response_text = await response.text()

                    if response.status != 200:
                        self._log(f"API 返回错误: HTTP {response.status}", "ERROR")
                        self._log(f"错误详情: {response_text[:500]}", "ERROR")
                        self.last_error = f"HTTP {response.status}: {response_text[:200]}"
                        return None, "api_error"

                    # 解析JSON
                    try:
                        result = json.loads(response_text)
                    except json.JSONDecodeError:
                        self._log(f"响应不是有效的JSON: {response_text[:200]}", "ERROR")
                        self.last_error = f"响应不是有效的JSON: {response_text[:100]}"
                        return None, "api_error"

                    # 提取内容
                    content = self._extract_content_from_response(result)

                    if content:
                        self._log(f"API 调用成功，返回内容长度: {len(content)}")
                        return content, None
                    else:
                        self._log(f"无法从响应中提取内容", "WARNING")
                        self._log(f"响应结构: {json.dumps(result, ensure_ascii=False)[:500]}", "DEBUG")
                        self.last_error = f"无法从响应中提取内容"
                        return None, "api_error"

            except asyncio.TimeoutError:
                self._log(f"API 调用超时 ({self.timeout}秒)", "ERROR")
                self.last_error = f"API 调用超时 ({self.timeout}秒)"
                return None, "timeout"
            except aiohttp.ClientError as e:
                self._log(f"HTTP 客户端错误: {e}", "ERROR")
                self.last_error = f"HTTP 客户端错误: {e}"
                return None, "connection_error"
            except Exception as e:
                self._log(f"API 调用异常: {e}", "ERROR")
                self.last_error = f"API 调用异常: {e}"
                import traceback
                traceback.print_exc()
                return None, "unknown_error"

        # 第一次尝试：直连
        if not self.session:
            self.session = self._make_session(use_proxy=False)
        content, error_type = await do_request(use_proxy=False)

        # 如果直连失败（网络错误），尝试代理
        if content is None and error_type in ("connection_error", "timeout"):
            proxy_url = self._get_proxy_url()
            if proxy_url:
                self._log("直连失败，降级尝试代理...")
                content, error_type = await do_request(use_proxy=True)
                if content is None and error_type == "connection_error":
                    self._log(f"代理 {proxy_url} 不可达，降级为直连失败")
            else:
                self._log("直连失败，且未配置代理")

        return content


def get_api_client(platform: str) -> UnifiedAPIClient:
    """获取对应平台的API客户端（统一版本）"""
    return UnifiedAPIClient(platform)


def _convert_markdown_to_json(markdown_text: str, original_data: dict) -> Optional[Dict[str, Any]]:
    """
    将LLM返回的Markdown文本转换为与原始输入结构一致的JSON。
    利用原始输入数据作为结构模板，从Markdown中提取内容填充。

    :param markdown_text: LLM返回的Markdown文本
    :param original_data: 原始输入JSON数据（作为结构模板）
    :return: 结构化JSON，失败返回None
    """
    try:
        import copy
        result = copy.deepcopy(original_data)
        content = result.get("content", result)

        # 按section标题切分Markdown
        sections = {}
        # 匹配 ## 一、 / ## 二、 / ## 三、 或 ## 1. / ## 2. / ## 3. 等形式
        section_pattern = r'##\s*(?:一|1)[、.．]\s*(.*?)(?=\n##\s*(?:二|三|2|3)[、.．]|\Z)'
        section2_pattern = r'##\s*(?:二|2)[、.．]\s*(.*?)(?=\n##\s*(?:三|3)[、.．]|\Z)'
        section3_pattern = r'##\s*(?:三|3)[、.．]\s*(.*?)(?=\n##|\Z)'

        match1 = re.search(section_pattern, markdown_text, re.DOTALL)
        match2 = re.search(section2_pattern, markdown_text, re.DOTALL)
        match3 = re.search(section3_pattern, markdown_text, re.DOTALL)

        sections['part1'] = match1.group(0) if match1 else ""
        sections['part2'] = match2.group(0) if match2 else ""
        sections['part3'] = match3.group(0) if match3 else ""

        # 如果三个section都为空，转换失败
        if not any(sections.values()):
            return None

        # === part1_work_summary ===
        if sections['part1'] and "part1_work_summary" in content:
            bullets = _extract_bullets(sections['part1'])
            if bullets:
                content["part1_work_summary"] = bullets

        # === part2_okr_structure ===
        if sections['part2'] and "part2_okr_structure" in content:
            _fill_okr_from_markdown(content["part2_okr_structure"], sections['part2'])

        # === part3_metrics ===
        if sections['part3'] and "part3_metrics" in content:
            bullets = _extract_bullets(sections['part3'])
            if bullets:
                metrics = content["part3_metrics"]
                if isinstance(metrics, dict):
                    metrics["下周重点工作"] = bullets

        return result
    except Exception:
        return None


def _extract_bullets(text: str) -> list:
    """从Markdown文本中提取bullet点或编号列表项"""
    lines = text.split('\n')
    bullets = []
    current_bullet = ""
    for line in lines:
        stripped = line.strip()
        # 跳过section标题行
        if stripped.startswith('#'):
            continue
        # 匹配 bullet: *, -, 1., 1) 等
        bullet_match = re.match(r'^[\*\-]\s+(.+)|^(\d+)[.）\)]\s*(.+)', stripped)
        if bullet_match:
            if current_bullet:
                bullets.append(current_bullet.strip())
            current_bullet = bullet_match.group(1) or bullet_match.group(3) or ""
        elif stripped and current_bullet:
            # 续行内容
            current_bullet += " " + stripped
        elif stripped and not current_bullet:
            # 非bullet的段落文本，也收集
            # 跳过纯分隔线
            if stripped == '---' or stripped.startswith('**汇报'):
                continue
            current_bullet = stripped
    if current_bullet:
        bullets.append(current_bullet.strip())
    return bullets


def _fill_okr_from_markdown(okr_structure: list, okr_text: str):
    """
    用Markdown中的OKR内容填充原始OKR结构的weekly_work字段。
    尝试按O/KR标题匹配，匹配不到则按顺序填充。
    """
    if not okr_structure or not okr_text:
        return

    # 提取所有KR段落：匹配 **KRn: ... 或 ###/#### KRn 等
    kr_sections = re.split(r'(?=\*\*KR\d|####?\s*KR\d)', okr_text)
    kr_contents = {}
    for section in kr_sections:
        kr_match = re.match(r'[\*#]*\s*KR(\d+)[：:\s]', section.strip())
        if kr_match:
            kr_id = f"KR{kr_match.group(1)}"
            bullets = _extract_bullets(section)
            if bullets:
                kr_contents[kr_id] = bullets

    # 填充到OKR结构中
    for o_item in okr_structure:
        if not isinstance(o_item, dict):
            continue
        key_results = o_item.get("key_results", [])
        for kr_item in key_results:
            if not isinstance(kr_item, dict):
                continue
            kr_id = kr_item.get("id", "")
            if kr_id in kr_contents:
                kr_item["weekly_work"] = kr_contents[kr_id]


async def llm_api_resp(
    attachment_file: str = None,
    platform: str = "DS",
    prompt_file: str = None,
    timeout: int = None,
    temperature: float = None
) -> Optional[Dict[str, Any]]:
    """
    LLM API 调用主函数（统一版）
    
    :param attachment_file: 附件文件路径（包含要处理的数据）
    :param platform: 平台名称 (DS/DB/KM)
    :param prompt_file: 提示词文件路径
    :param timeout: 超时时间（秒）
    :param temperature: 温度参数（可选）
    :return: 优化后的数据，失败返回 None
    """
    
    def log_msg(msg, level="INFO"):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] [LLM-API] {msg}", flush=True)
    
    # 处理超时参数 - 优先使用传入的，然后从配置获取
    if timeout is None:
        timeout = get_config_value("timeout", default=300)
    
    log_msg(f"平台: {platform}, 超时: {timeout}秒")
    
    # 1. 检查附件文件
    if not attachment_file or not os.path.exists(attachment_file):
        log_msg(f"附件文件不存在: {attachment_file}", "ERROR")
        return None
    
    # 2. 读取附件数据
    try:
        with open(attachment_file, 'r', encoding='utf-8') as f:
            attachment_data = json.load(f)
        log_msg(f"附件数据加载成功: {os.path.basename(attachment_file)}")
        log_msg(f"数据大小: {len(json.dumps(attachment_data, ensure_ascii=False))} 字符")
    except Exception as e:
        log_msg(f"读取附件失败: {e}", "ERROR")
        return None
    
    # 3. 读取提示词
    prompt_content = ""
    
    # 优先使用传入的 prompt_file
    if prompt_file and os.path.exists(prompt_file):
        prompt_path = prompt_file
        log_msg(f"使用传入的提示词文件: {prompt_path}")
    else:
        prompt_path = None
    
    if prompt_path:
        try:
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt_content = f.read()
            log_msg(f"提示词加载成功，长度: {len(prompt_content)} 字符")
        except Exception as e:
            log_msg(f"读取提示词失败: {e}", "WARNING")
    
    # 4. 构建消息
    messages = []
    
    # 系统提示
    system_prompt = prompt_content if prompt_content else "你是一个AI助手。请根据用户提供的数据完成任务。"
    messages.append({"role": "system", "content": system_prompt})
    
    # 用户消息 - 纯数据，业务指令由 prompt_file (system prompt) 控制
    data_str = json.dumps(attachment_data, ensure_ascii=False, indent=2)

    # 数据大小检查
    if len(data_str) > 100000:  # 10万字符
        log_msg(f"数据较大 ({len(data_str)} 字符)，可能超过token限制", "WARNING")

    user_content = data_str
    messages.append({"role": "user", "content": user_content})
    
    # 5. 获取API客户端并调用
    try:
        async with get_api_client(platform) as client:
            # 检查API是否可用
            if not await client.check_api_available():
                log_msg("API不可用（密钥未配置或无效）", "WARNING")
                return None
            
            # 设置超时
            client.timeout = timeout
            
            # 调用API
            log_msg("正在调用API...")
            start_time = datetime.now()
            
            response_text = await client.call_api(messages, temperature)
            
            elapsed = (datetime.now() - start_time).total_seconds()
            
            if not response_text:
                log_msg(f"API返回为空 (耗时: {elapsed:.1f}秒)", "ERROR")
                return None
            
            log_msg(f"API调用成功，响应长度: {len(response_text)} 字符 (耗时: {elapsed:.1f}秒)")

            # 保存原始API响应到文件
            try:
                try:
                    rsp_dir = config.get_path("llm_response_dir")
                except Exception:
                    rsp_dir = Path(__file__).parent / "llmRsp"
                rsp_dir.mkdir(exist_ok=True)
                rsp_filename = f"{platform}_api_rsp__{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
                rsp_filepath = rsp_dir / rsp_filename
                with open(rsp_filepath, 'w', encoding='utf-8') as rf:
                    rf.write(response_text)
                log_msg(f"原始响应已保存: {rsp_filepath}")
            except Exception as save_err:
                log_msg(f"保存原始响应失败: {save_err}", "WARNING")
            
            # 6. 尝试解析JSON响应
            try:
                # 查找JSON部分（如果响应包含markdown代码块）
                json_str = response_text
                
                # 提取 ```json ... ``` 或 ``` ... ``` 中的内容
                json_pattern = r'```(?:json)?\n(.*?)\n```'
                match = re.search(json_pattern, response_text, re.DOTALL)
                if match:
                    json_str = match.group(1)
                    log_msg("从markdown代码块中提取JSON")
                
                # 清理可能的额外文本
                json_str = json_str.strip()
                
                # 尝试解析JSON
                if json_str.startswith('{') and json_str.endswith('}'):
                    result_data = json.loads(json_str)
                    # 验证 JSON 结构是否符合预期（包含 content 或原始数据的关键字段）
                    # 如果 LLM 返回了自己的格式（如 {"answer":"..."}）而非原始结构，
                    # 需要尝试从中提取结构化数据
                    _content = result_data.get("content", result_data)
                    _has_expected_structure = (
                        isinstance(_content, dict) and (
                            "part1_work_summary" in _content or
                            "part2_okr_structure" in _content or
                            "part3_metrics" in _content or
                            "report_type" in result_data
                        )
                    )
                    if _has_expected_structure:
                        log_msg("响应解析为JSON成功（结构匹配）")
                    else:
                        log_msg("响应是JSON但结构不匹配预期，尝试Markdown→JSON转换...", "WARNING")
                        # 提取文本内容（可能在 answer、content、text 等字段中）
                        _text = (result_data.get("answer") or
                                 result_data.get("text") or
                                 result_data.get("content") or
                                 result_data.get("optimized_content") or "")
                        if isinstance(_text, str) and _text and attachment_data:
                            converted = _convert_markdown_to_json(_text, attachment_data)
                            if converted:
                                log_msg("从JSON响应文本中提取结构化数据成功")
                                result_data = converted
                            else:
                                log_msg("结构转换失败，保留原始JSON响应", "WARNING")
                elif json_str.startswith('[') and json_str.endswith(']'):
                    # 如果是数组，包装成对象
                    array_data = json.loads(json_str)
                    result_data = {"optimized_content": array_data}
                    log_msg("响应解析为JSON数组")
                else:
                    # 不是JSON，尝试从Markdown文本中提取结构化数据
                    log_msg("响应不是JSON格式，尝试从文本中提取结构化数据...")
                    converted = _convert_markdown_to_json(response_text, attachment_data)
                    if converted:
                        log_msg("Markdown→JSON转换成功")
                        result_data = converted
                    else:
                        log_msg("Markdown→JSON转换失败，返回原始文本", "WARNING")
                        result_data = {
                            "optimized_content": response_text,
                            "raw_response": response_text,
                            "format": "text"
                        }
                
                return result_data
                
            except json.JSONDecodeError as e:
                log_msg(f"JSON解析失败: {e}", "WARNING")
                # 返回原始文本
                return {
                    "optimized_content": response_text,
                    "raw_response": response_text,
                    "parse_error": str(e)
                }
            
    except Exception as e:
        log_msg(f"API调用过程异常: {e}", "ERROR")
        import traceback
        traceback.print_exc()
        return None


async def main():
    """测试用主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="LLM API 测试工具")
    parser.add_argument("file", nargs="?", help="附件文件路径")
    parser.add_argument("-p", "--platform", default="BS", choices=["BS","DS", "DB", "KM"], help="平台 (默认: BS)")
    parser.add_argument("-P", "--prompt", help="提示词文件路径")
    parser.add_argument("-t", "--timeout", type=int, default=None, help="超时时间")
    parser.add_argument("-T", "--temperature", type=float, help="温度参数")
    parser.add_argument("--debug", action="store_true", help="调试模式")
    
    args = parser.parse_args()
    
    if args.file:
        result = await llm_api_resp(
            attachment_file=args.file,
            platform=args.platform,
            prompt_file=args.prompt,
            timeout=args.timeout,
            temperature=args.temperature
        )
        
        if result:
            print("\n" + "="*60)
            print("✅ API调用成功，结果预览:")
            print("="*60)
            
            # 智能预览
            if "optimized_content" in result:
                preview = result["optimized_content"]
                if len(preview) > 1000:
                    preview = preview[:1000] + "...\n[内容已截断]"
                print(preview)
            else:
                preview = json.dumps(result, ensure_ascii=False, indent=2)
                if len(preview) > 1000:
                    preview = preview[:1000] + "...\n[内容已截断]"
                print(preview)
            
            # 保存结果到文件（可选）
            output_file = f"api_response_{args.platform}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"\n📁 完整结果已保存到: {output_file}")
        else:
            print("\n❌ API调用失败")
    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())