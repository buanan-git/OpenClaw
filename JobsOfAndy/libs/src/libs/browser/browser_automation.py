#!/usr/bin/env python3
"""
浏览器自动化通用模块 V1.0
整合自 llmchat_final.py 的核心功能
提供：BrowserManager, HistoryManager, BaseElementFinder, UI工具

使用方式：
    from browser_automation import BrowserManager, HistoryManager, BaseElementFinder
"""

import json
import asyncio
import os
import platform
import subprocess
import random
import signal
import socket
import time
import re
from datetime import datetime

# ==================== 调试设置 ====================

DEBUG = False

def set_debug(debug_mode):
    """设置调试模式"""
    global DEBUG
    DEBUG = debug_mode

def dprint(*args, **kwargs):
    """调试打印"""
    if DEBUG:
        print(*args, **kwargs, flush=True)

def iprint(*args, **kwargs):
    """信息打印"""
    print(*args, **kwargs, flush=True)


# ==================== 端口检查工具函数 ====================

def is_port_in_use(port):
    """检查端口是否被占用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.bind(('127.0.0.1', port))
            return False
    except (socket.error, OSError):
        return True


def get_available_port(start=9223, end=9299):
    """获取一个可用的调试端口（跳过被占用的）"""
    ports = list(range(start, end + 1))
    random.shuffle(ports)  # 随机顺序尝试
    for port in ports:
        if not is_port_in_use(port):
            return port
    # 如果都不可用，返回默认端口
    return random.randint(start, end)


# ==================== HistoryManager ====================

class HistoryManager:
    """通用历史记录管理器 - 从llmchat_final移植"""
    
    def __init__(self, name, platform=None, config=None, base_dir=None):
        """
        初始化历史记录管理器
        Args:
            name: 记录名称（如 'copy_button', 'main_content'）
            platform: 平台名称（用于区分不同平台的历史记录，如 'DeepSeek', 'OKR'）
            config: 配置对象（可选）
            base_dir: 基础目录（可选，用于没有config的情况）
        """
        self.name = name
        self.platform = platform
        self.cached_element = None
        self.cached_box = None
        
        # 构建历史文件名
        if platform:
            self.history_name = f"{name}_{platform}"
        else:
            self.history_name = name
        
        iprint(f"[历史] 初始化 {self.history_name}")
        
        # 默认值
        self.max_records = 5
        self.history = []
        self.history_file = None
        
        # 尝试获取历史文件路径
        try:
            if config and hasattr(config, 'get_history_file'):
                # 使用配置对象
                self.history_file = config.get_history_file(name, platform)
            else:
                # 使用基础目录
                if base_dir:
                    history_dir = os.path.join(base_dir, "history")
                else:
                    # 默认使用当前工作目录的history子目录
                    script_dir = os.path.dirname(os.path.abspath(__file__))
                    history_dir = os.path.join(script_dir, "history")
                
                os.makedirs(history_dir, exist_ok=True)
                self.history_file = os.path.join(history_dir, f"{self.history_name}.json")
            
            iprint(f"[历史] 文件路径: {self.history_file}")
            
            # 从配置加载max_records（如果有）
            if config and hasattr(config, 'config') and 'history' in config.config:
                self.max_records = config.config['history'].get('max_records', 5)
        except Exception as e:
            iprint(f"[历史] 获取历史文件路径失败: {e}")
            self.history_file = None
        
        # 加载历史记录
        if self.history_file and os.path.exists(self.history_file):
            self.history = self._load()
            iprint(f"[历史] {self.history_name} 加载 {len(self.history)} 条记录")
    
    def _load(self):
        """加载历史记录"""
        if not self.history_file:
            return []
        
        try:
            with open(self.history_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if not isinstance(data, list):
                    return []
                
                # 按时间戳排序，最新的在前
                data.sort(key=lambda r: -r.get('timestamp', 0))
                if len(data) > self.max_records:
                    data = data[:self.max_records]
                
                return data
        except Exception as e:
            iprint(f"[历史] {self.history_name} 加载失败: {e}")
            return []
    
    def save(self, x, y, metadata=None):
        """保存成功坐标"""
        try:
            record = {
                'x': float(x),
                'y': float(y),
                'timestamp': time.time(),
                'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            
            if metadata:
                # 确保metadata中有完整的box信息
                if 'box' not in metadata and 'width' in metadata and 'height' in metadata:
                    metadata['box'] = {
                        'x': x - metadata.get('width', 0) / 2,
                        'y': y - metadata.get('height', 0) / 2,
                        'width': metadata.get('width', 0),
                        'height': metadata.get('height', 0)
                    }
                
                # 确保有classes字段
                if 'classes' not in metadata:
                    metadata['classes'] = metadata.get('class', '')
                
                # 确保有tooltip字段
                if 'tooltip' not in metadata:
                    metadata['tooltip'] = ''
                
                record['metadata'] = metadata
            else:
                # 创建基本的metadata
                record['metadata'] = {
                    'tooltip': '',
                    'classes': '',
                    'aria': '',
                    'title': '',
                    'box': {
                        'x': x - 17,
                        'y': y - 17,
                        'width': 34,
                        'height': 34
                    }
                }
            
            self.history.append(record)
            
            # 按时间戳排序并保留最新的
            self.history.sort(key=lambda r: -r['timestamp'])
            self.history = self.history[:self.max_records]
            
            # 保存到文件
            if self.history_file:
                os.makedirs(os.path.dirname(self.history_file), exist_ok=True)
                with open(self.history_file, 'w', encoding='utf-8') as f:
                    json.dump(self.history, f, indent=2, ensure_ascii=False)
            
            iprint(f"[历史] 已保存坐标 ({x:.0f}, {y:.0f})")
            return True
        except Exception as e:
            iprint(f"[历史] {self.history_name} 保存失败: {e}")
            return False
    
    def get_best_coord(self):
        """获取最佳历史坐标"""
        if self.history and len(self.history) > 0:
            best = self.history[0]
            return (best['x'], best['y'])
        return None
    
    def get_best_coord_with_metadata(self):
        """获取最佳历史坐标及元数据"""
        if self.history and len(self.history) > 0:
            best = self.history[0]
            return {
                'x': best['x'],
                'y': best['y'],
                'metadata': best.get('metadata', {}),
                'timestamp': best.get('timestamp', 0)
            }
        return None
    
    def extract_stable_features(self):
        """从历史记录提取稳定的特征"""
        if not self.history:
            return {}
        
        classes_count = {}
        tooltips = set()
        sizes = []
        
        for record in self.history[:3]:
            metadata = record.get('metadata', {})
            
            classes = metadata.get('classes', '')
            for cls in classes.split():
                classes_count[cls] = classes_count.get(cls, 0) + 1
            
            if metadata.get('tooltip'):
                tooltips.add(metadata['tooltip'])
            
            if metadata.get('box'):
                sizes.append((metadata['box']['width'], metadata['box']['height']))
        
        stable_classes = [cls for cls, count in classes_count.items() 
                         if count >= len(self.history) // 2]
        
        avg_width = sum(w for w, _ in sizes) / len(sizes) if sizes else None
        avg_height = sum(h for _, h in sizes) / len(sizes) if sizes else None
        
        return {
            'stable_classes': stable_classes,
            'tooltips': list(tooltips),
            'avg_width': avg_width,
            'avg_height': avg_height
        }
    
    def update_cache(self, element, box):
        """更新缓存"""
        self.cached_element = element
        self.cached_box = box
    
    async def get_cached(self, page, tolerance=10):
        """获取缓存的元素"""
        if self.cached_element and self.cached_box:
            try:
                is_connected = await page.evaluate("el => el.isConnected", self.cached_element)
                if is_connected:
                    new_box = await self.cached_element.bounding_box()
                    if new_box and abs(new_box['x'] - self.cached_box['x']) < tolerance:
                        return self.cached_element
            except:
                pass
        return None
    
    def clear_cache(self):
        """清除缓存"""
        self.cached_element = None
        self.cached_box = None


# ==================== BaseElementFinder ====================

class BaseElementFinder:
    """通用元素查找器 - 从llmchat_final移植"""
    
    def __init__(self, page, platform_name, element_name, history_manager):
        self.page = page
        self.platform_name = platform_name
        self.element_name = element_name
        self.history = history_manager
        self._closed = False
    
    def mark_closed(self):
        """标记为已关闭"""
        self._closed = True
    
    async def safe_find(self, coro, error_msg="操作失败"):
        """安全的查找操作"""
        if self._closed:
            raise asyncio.CancelledError()
        
        try:
            return await coro
        except Exception as e:
            error_str = str(e).lower()
            if any(keyword in error_str for keyword in ['target closed', 'page closed', 'browser closed']):
                raise asyncio.CancelledError()
            dprint(f"  [安全退出] {error_msg}: {e}")
            return None
    
    async def find_by_history(self, selectors, validator_func, search_radius=50):
        """根据历史记录查找元素"""
        try:
            await self.page.evaluate('1')
        except:
            dprint("  页面已关闭，find_by_history 退出")
            return None
        
        best_coord = self.history.get_best_coord()
        if not best_coord:
            iprint(f"  [历史] 无{self.element_name}历史记录")
            return None
        
        target_x, target_y = best_coord
        iprint(f"  [历史] {self.element_name} 使用坐标 ({target_x:.0f}, {target_y:.0f}) 半径:{search_radius}px")
        
        total_elements = 0
        for selector in selectors:
            try:
                elements = await self.page.locator(selector).all()
                
                for elem in elements:
                    total_elements += 1
                    if not await elem.is_visible():
                        continue
                    
                    box = await elem.bounding_box()
                    if not box:
                        continue
                    
                    center_x = box['x'] + box['width'] / 2
                    center_y = box['y'] + box['height'] / 2
                    
                    if abs(center_x - target_x) < search_radius and abs(center_y - target_y) < search_radius:
                        is_valid, metadata = await validator_func(elem)
                        if is_valid:
                            iprint(f"  [OK] 历史附近找到 {self.element_name}")
                            self.history.update_cache(elem, box)
                            self.history.save(box['x'] + box['width']/2, box['y'] + box['height']/2, metadata)
                            return elem
            except Exception as e:
                continue
        
        iprint(f"  [历史] 共检查 {total_elements} 个元素，未找到匹配")
        return None
    
    async def find_by_area(self, center_x, center_y, selectors, validator_func, radius=100):
        """在指定区域查找元素"""
        search_area = {
            'x_min': center_x - radius,
            'x_max': center_x + radius,
            'y_min': center_y - radius,
            'y_max': center_y + radius,
        }
        
        iprint(f"  [区域] 搜索范围: X[{search_area['x_min']:.0f}-{search_area['x_max']:.0f}] Y[{search_area['y_min']:.0f}-{search_area['y_max']:.0f}]")
        
        candidates = []
        total_elements = 0
        
        for selector in selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    total_elements += 1
                    if not await elem.is_visible():
                        continue
                    
                    box = await elem.bounding_box()
                    if not box:
                        continue
                    
                    center_x_elem = box['x'] + box['width'] / 2
                    center_y_elem = box['y'] + box['height'] / 2
                    
                    if (search_area['x_min'] <= center_x_elem <= search_area['x_max'] and
                        search_area['y_min'] <= center_y_elem <= search_area['y_max']):
                        
                        distance = abs(center_x_elem - center_x) + abs(center_y_elem - center_y)
                        
                        is_valid, metadata = await validator_func(elem)
                        if is_valid:
                            candidates.append({
                                'element': elem,
                                'box': box,
                                'metadata': metadata,
                                'distance': distance
                            })
            except Exception as e:
                continue
        
        if candidates:
            candidates.sort(key=lambda x: x['distance'])
            best = candidates[0]
            
            self.history.update_cache(best['element'], best['box'])
            self.history.save(best['box']['x'] + best['box']['width']/2, 
                            best['box']['y'] + best['box']['height']/2, 
                            best.get('metadata'))
            
            iprint(f"  [OK] 选择最佳候选: ({best['box']['x']:.0f}, {best['box']['y']:.0f}) 距离:{best['distance']:.0f}px")
            return best['element']
        
        iprint(f"  [区域] 共检查 {total_elements} 个元素，未找到匹配")
        return None
    
    async def find_all_in_area(self, center_x, center_y, selectors, validator_func, radius=100):
        """在指定区域查找所有符合条件的元素"""
        search_area = {
            'x_min': center_x - radius,
            'x_max': center_x + radius,
            'y_min': center_y - radius,
            'y_max': center_y + radius,
        }
        
        results = []
        
        for selector in selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if not await elem.is_visible():
                        continue
                    
                    box = await elem.bounding_box()
                    if not box:
                        continue
                    
                    center_x_elem = box['x'] + box['width'] / 2
                    center_y_elem = box['y'] + box['height'] / 2
                    
                    if (search_area['x_min'] <= center_x_elem <= search_area['x_max'] and
                        search_area['y_min'] <= center_y_elem <= search_area['y_max']):
                        
                        is_valid, metadata = await validator_func(elem)
                        if is_valid:
                            results.append({
                                'element': elem,
                                'box': box,
                                'metadata': metadata,
                                'distance': abs(center_x_elem - center_x) + abs(center_y_elem - center_y)
                            })
            except Exception as e:
                continue
        
        results.sort(key=lambda x: x['distance'])
        return results


# ==================== BrowserManager ====================

class BrowserManager:
    """浏览器管理器 - 从llmchat_final移植，支持无头模式"""
    
    def __init__(self, config=None, chrome_path=None, debug_dir=None, 
                 headless=False, screenshot_on_error=True, state_file=None):
        """
        初始化浏览器管理器
        Args:
            config: 配置对象（可选）
            chrome_path: Chrome浏览器路径
            debug_dir: 调试目录
            headless: 是否使用无头模式
            screenshot_on_error: 错误时是否截图
            state_file: 状态文件路径
        """
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self.cdp_port = None
        self.browser_pid = None
        self.browser_process = None
        
        # 配置参数
        self.headless = headless
        self.screenshot_on_error = screenshot_on_error
        
        # 路径配置
        self.chrome_path = chrome_path
        self.debug_dir = debug_dir
        self.state_file = state_file
        
        # 如果提供了config对象，从config加载
        if config:
            self._load_from_config(config)
        
        # 如果没有指定chrome_path，自动查找
        if not self.chrome_path:
            self.chrome_path = self._find_chrome_path()
        
        # 确保调试目录存在
        if self.debug_dir:
            os.makedirs(self.debug_dir, exist_ok=True)
            # 创建截图子目录
            self.screenshot_dir = os.path.join(self.debug_dir, "screenshots")
            os.makedirs(self.screenshot_dir, exist_ok=True)
    
    def _load_from_config(self, config):
        """从配置对象加载设置"""
        try:
            if hasattr(config, 'get_chrome_path'):
                self.chrome_path = config.get_chrome_path()
            
            if hasattr(config, 'get_path'):
                debug_dir = config.get_path("browser_debug_dir")
                if debug_dir:
                    self.debug_dir = debug_dir
            
            if hasattr(config, 'get_browser_state_file'):
                state_file = config.get_browser_state_file()
                if state_file:
                    self.state_file = state_file
            
            if hasattr(config, 'should_use_headless'):
                self.headless = config.should_use_headless
            
            if hasattr(config, 'screenshot_on_error'):
                self.screenshot_on_error = config.screenshot_on_error
        except Exception as e:
            iprint(f"[BrowserManager] 从配置加载失败: {e}")
    
    def _find_chrome_path(self):
        """查找Chromium内核浏览器路径（Chrome > Edge，跨平台）"""
        system = platform.system()

        if system == "Windows":
            # Chrome
            chrome_paths = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Users\%USERNAME%\AppData\Local\Google\Chrome\Application\chrome.exe"
            ]
            for path in chrome_paths:
                expanded = os.path.expandvars(path)
                if os.path.exists(expanded):
                    return expanded
            # Edge (Chromium)
            edge_paths = [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ]
            for path in edge_paths:
                if os.path.exists(path):
                    iprint("[浏览器] 未找到Chrome，使用Edge替代")
                    return path

        elif system == "Darwin":  # macOS
            # Chrome
            chrome_paths = [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            ]
            for path in chrome_paths:
                if os.path.exists(path):
                    return path
            which_chrome = subprocess.run(
                ["which", "google-chrome"], capture_output=True, text=True
            )
            if which_chrome.returncode == 0:
                return which_chrome.stdout.strip()
            # Edge (Chromium)
            edge_paths = [
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                os.path.expanduser("~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            ]
            for path in edge_paths:
                if os.path.exists(path):
                    iprint("[浏览器] 未找到Chrome，使用Edge替代")
                    return path

        else:  # Linux
            # Chrome
            for cmd in ["google-chrome", "google-chrome-stable"]:
                result = subprocess.run(f"which {cmd}", shell=True, capture_output=True, text=True)
                if result.returncode == 0:
                    return result.stdout.strip()
            # Edge
            result = subprocess.run("which microsoft-edge-stable", shell=True, capture_output=True, text=True)
            if result.returncode == 0:
                iprint("[浏览器] 未找到Chrome，使用Edge替代")
                return result.stdout.strip()
            # Chromium
            for cmd in ["chromium", "chromium-browser"]:
                result = subprocess.run(f"which {cmd}", shell=True, capture_output=True, text=True)
                if result.returncode == 0:
                    return result.stdout.strip()

        return None
    
    def save_state(self):
        """保存浏览器状态到文件"""
        if self.cdp_port and self.browser_pid and self.state_file:
            state = {
                "cdp_port": self.cdp_port,
                "browser_pid": self.browser_pid,
                "timestamp": time.time()
            }
            try:
                os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
                with open(self.state_file, "w", encoding="utf-8") as f:
                    json.dump(state, f)
                iprint(f"[浏览器] 状态已保存到 {self.state_file}")
            except Exception as e:
                iprint(f"[浏览器] 保存状态失败: {e}")
    
    def load_state(self):
        """从文件加载浏览器状态"""
        if not self.state_file or not os.path.exists(self.state_file):
            return False

        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                state = json.load(f)

            port = state.get("cdp_port")
            pid = state.get("browser_pid")
            timestamp = state.get("timestamp", 0)

            # 端口是主要判断依据：CDP 端口在监听 = 浏览器存活
            # 同时验证 PID 仍在运行，防止端口被其他平台的 Chrome 进程抢占后误连接
            # 注意：macOS 上 open 命令的 PID 立即退出，因此 macOS 跳过 PID 验证
            if port and is_port_in_use(port):
                if pid and platform.system() != "Darwin" and not self._is_process_running(pid):
                    # 端口在用但 PID 已死 → 端口被其他进程（如另一个平台的 Chrome）占用
                    iprint(f"[浏览器] 端口 {port} 被占用但 PID={pid} 已不存在，疑似端口冲突，放弃复用")
                    try:
                        if self.state_file and os.path.exists(self.state_file):
                            os.remove(self.state_file)
                            iprint(f"[浏览器] 已清理冲突状态文件: {self.state_file}")
                    except Exception:
                        pass
                    return False
                self.cdp_port = port
                self.browser_pid = pid
                iprint(f"[浏览器] 从文件加载状态成功: 端口={self.cdp_port}, PID={self.browser_pid}")
                return True
            elif port:
                # 增强日志：记录详细信息
                age_seconds = time.time() - timestamp if timestamp else 0
                iprint(f"[浏览器] 端口 {port} 未监听，浏览器可能已关闭 (状态文件时间戳: {age_seconds:.0f}秒前)")
                iprint(f"[浏览器] 记录的PID={pid}, 进程运行状态={self._is_process_running(pid)}")
                # 加载失败时清理状态文件
                try:
                    if self.state_file and os.path.exists(self.state_file):
                        os.remove(self.state_file)
                        iprint(f"[浏览器] 已清理失效状态文件: {self.state_file}")
                except Exception as cleanup_err:
                    iprint(f"[浏览器] 清理状态文件失败: {cleanup_err}")

        except Exception as e:
            iprint(f"[浏览器] 加载状态失败: {e}")

        return False
    
    def _is_process_running(self, pid):
        """检查进程是否在运行"""
        if not pid:
            return False
        try:
            if platform.system() == "Windows":
                result = subprocess.run(f'tasklist /FI "PID eq {pid}"',
                                       shell=True, capture_output=True,
                                       text=True, encoding='gbk', errors='ignore')
                return str(pid) in result.stdout
            else:
                os.kill(pid, 0)
                return True
        except:
            return False
    
    async def connect_to_existing(self):
        """连接到已存在的浏览器"""
        if not self.cdp_port:
            iprint("[浏览器] 无 CDP 端口，无法连接")
            return False

        # 清理旧的 playwright 实例，防止资源泄露
        await self._cleanup_playwright()

        try:
            from playwright.async_api import async_playwright

            iprint(f"[浏览器] 尝试连接 CDP 端口 {self.cdp_port}...")
            self.playwright = await async_playwright().start()
            # Cycle 33: 添加20s超时 — connect_over_cdp() 无 timeout 参数，
            # 当 CDP 端口处于半开状态（TCP 连接正常但 CDP 协议 handler 挂死）时会无限阻塞
            self.browser = await asyncio.wait_for(
                self.playwright.chromium.connect_over_cdp(
                    f"http://127.0.0.1:{self.cdp_port}"
                ),
                timeout=20
            )

            contexts = self.browser.contexts
            if contexts:
                self.context = contexts[0]
                pages = self.context.pages
                if pages:
                    # ===== 诊断日志：打印所有标签页 =====
                    iprint(f"[浏览器] 当前共有 {len(pages)} 个标签页:")
                    target_url = getattr(self, 'target_url', None)
                    matched_pages = []  # 存储匹配的标签页

                    for i, page in enumerate(pages):
                        try:
                            current_url = page.url
                            iprint(f"  标签页 #{i}: {current_url[:80]}...")
                            if target_url and target_url in current_url:
                                matched_pages.append((i, page, current_url))
                        except:
                            iprint(f"  标签页 #{i}: [无法获取URL]")
                            continue

                    # 如果有目标 URL，选择最后一个匹配的标签页（最新的）
                    if matched_pages:
                        # 选择最后一个匹配的标签页（通常是最新打开的）
                        last_match = matched_pages[-1]
                        self.page = last_match[1]
                        iprint(f"[浏览器] 复用标签页 #{last_match[0]} (最新匹配): {last_match[2][:50]}...")
                        return True
                    elif pages:
                        # 没有找到目标 URL 的标签页，使用最后一个标签页（最新打开的）
                        self.page = pages[-1]
                        iprint(f"[浏览器] 未找到匹配URL，使用最后一个标签页")
                        return True
                else:
                    self.page = await self.context.new_page()
                    iprint("[浏览器] 创建新页面")
                    return True

            iprint("[浏览器] 未找到现有的context")
            return False
        except Exception as e:
            # 增强错误日志
            iprint(f"[浏览器] 连接失败: {type(e).__name__}: {e}")
            if "ECONNREFUSED" in str(e) or "Connection refused" in str(e):
                iprint(f"[浏览器] 端口 {self.cdp_port} 拒绝连接，浏览器可能已崩溃")
            elif "timeout" in str(e).lower():
                iprint(f"[浏览器] 连接超时，浏览器可能无响应")
            # 连接失败时清理：终止进程、删除状态文件
            await self._cleanup_playwright()
            self._cleanup_stale_browser()
            return False

    def _cleanup_stale_browser(self):
        """清理失效的浏览器进程和状态文件"""
        # 1. 终止关联的 Chrome 进程
        if self.browser_pid:
            try:
                if self._is_process_running(self.browser_pid):
                    iprint(f"[浏览器] 终止失效进程 PID={self.browser_pid}")
                    if platform.system() == "Windows":
                        subprocess.run(f'taskkill /F /PID {self.browser_pid}',
                                      shell=True, capture_output=True)
                    else:
                        os.kill(self.browser_pid, signal.SIGTERM)
            except Exception as e:
                iprint(f"[浏览器] 终止进程失败: {e}")

        # 1b. macOS: PID 不可靠（open 命令立即退出），通过端口找到真正的 Chrome 进程
        if self.cdp_port and platform.system() == "Darwin":
            try:
                result = subprocess.run(
                    ["lsof", "-ti", f":{self.cdp_port}"],
                    capture_output=True, text=True, timeout=5
                )
                pids = result.stdout.strip().split()
                for pid_str in pids:
                    try:
                        pid = int(pid_str)
                        iprint(f"[浏览器] macOS: 终止占用端口 {self.cdp_port} 的进程 PID={pid}")
                        os.kill(pid, signal.SIGTERM)
                    except (ValueError, ProcessLookupError):
                        pass
            except Exception as e:
                iprint(f"[浏览器] macOS 端口清理异常: {e}")

        # 2. 删除状态文件
        if self.state_file and os.path.exists(self.state_file):
            try:
                os.remove(self.state_file)
                iprint(f"[浏览器] 已删除失效状态文件: {self.state_file}")
            except Exception as e:
                iprint(f"[浏览器] 删除状态文件失败: {e}")

        # 3. 清空内部状态
        self.browser_pid = None
        self.cdp_port = None

    async def _cleanup_playwright(self):
        """清理 playwright 资源"""
        try:
            if self.browser:
                await self.browser.close()
                self.browser = None
        except Exception:
            pass
        try:
            if self.playwright:
                await self.playwright.stop()
                self.playwright = None
        except Exception:
            pass
        self.context = None
        self.page = None
            
    async def launch_new(self, url=None):
        """启动新浏览器（增强版）"""
        # 立即打印诊断信息（避免被截断）
        import sys, time as _time
        _ln_t0 = _time.time()
        def _lnp(tag):
            sys.stderr.write(f"[LAUNCH-PROBE] {tag}: +{(_time.time()-_ln_t0)*1000:.0f}ms\n")
            sys.stderr.flush()
        _lnp("enter")
        sys.stderr.write(f"[浏览器-DIAG] launch_new 开始执行, chrome_path={self.chrome_path}\n")
        sys.stderr.flush()

        if not self.chrome_path:
            system = platform.system()
            iprint("[X] 未找到 Chrome 或 Edge 浏览器！本工具需要 Chromium 内核浏览器才能运行。")
            if system == "Darwin":
                iprint("    请安装 Chrome: https://www.google.com/chrome/")
                iprint("    或使用 Homebrew: brew install --cask google-chrome")
                iprint("    (Edge 也可以: brew install --cask microsoft-edge)")
                iprint("\n    正在打开 Chrome 下载页面...")
                try:
                    import webbrowser
                    webbrowser.open("https://www.google.com/chrome/")
                except Exception:
                    pass
            elif system == "Linux":
                iprint("    请安装 Chrome: sudo apt install google-chrome-stable")
                iprint("    或 Edge: https://www.microsoft.com/edge")
                iprint("    或 Chromium: sudo apt install chromium-browser")
            else:
                iprint("    请下载安装 Chrome: https://www.google.com/chrome/")
                iprint("    或 Edge: https://www.microsoft.com/edge")
                iprint("\n    正在打开 Chrome 下载页面...")
                try:
                    import webbrowser
                    webbrowser.open("https://www.google.com/chrome/")
                except Exception:
                    pass
            return False

        # 清理旧的 playwright 实例，防止资源泄露
        sys.stderr.write(f"[浏览器-DIAG] 开始清理旧 playwright 实例\n")
        sys.stderr.flush()
        await self._cleanup_playwright()
        sys.stderr.write(f"[浏览器-DIAG] 清理完成\n")
        sys.stderr.flush()
        _lnp("cleanup_playwright_done")

        # 使用端口检查函数获取可用端口
        self.cdp_port = get_available_port(9223, 9299)
        sys.stderr.write(f"[浏览器-DIAG] 选择的端口: {self.cdp_port}\n")
        sys.stderr.flush()
        _lnp(f"port_picked({self.cdp_port})")

        iprint(f"\n[浏览器] 启动新浏览器，调试端口: {self.cdp_port}")
        iprint(f"[浏览器] 模式: {'无头' if self.headless else '有头'}")
        iprint(f"[浏览器] Chrome路径: {self.chrome_path}")

        # 构建用户数据目录
        user_data_dir = os.path.abspath(self.debug_dir) if self.debug_dir else os.path.abspath("./chrome_data")
        os.makedirs(user_data_dir, exist_ok=True)

        # 清理 Chrome SingletonLock 文件（残留会导致新实例拒绝启动 CDP 端口）
        for lock_name in ["SingletonLock", "SingletonCookie", "SingletonSocket"]:
            lock_file = os.path.join(user_data_dir, lock_name)
            if os.path.exists(lock_file):
                try:
                    os.remove(lock_file)
                    iprint(f"[浏览器] 已清理残留锁文件: {lock_name}")
                except Exception as e:
                    iprint(f"[浏览器] 清理锁文件失败: {lock_name} - {e}")

        # 清理 Chrome lockfile（残留会导致新实例拒绝启动，cc4qa 确认的根因）
        lockfile = os.path.join(user_data_dir, "lockfile")
        if os.path.exists(lockfile):
            try:
                os.remove(lockfile)
                iprint(f"[浏览器] 已清理残留 lockfile")
            except Exception as e:
                iprint(f"[浏览器] 清理 lockfile 失败: {e}")

        # 构建启动命令
        cmd = [
            self.chrome_path,
            f"--remote-debugging-port={self.cdp_port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=TranslateUI",
            "--disable-sync",
            "--disable-extensions",
            "--disable-blink-features=AutomationControlled",  # 防止被检测
            "--no-restore-on-startup",           # 不恢复上次会话标签页
            "--disable-session-crashed-bubble",  # 禁止"恢复崩溃会话"弹窗
            "--disable-gpu",                     # GPU保护: 防止Windows非headless模式Chrome崩溃
            "--lang=en-US",                      # 强制英文locale，避免中文输入法弹窗阻塞CDP初始化
        ]

        # 注意：不加 --restore-last-session，避免恢复上次会话标签页导致与新标签页冲突（出现两个标签页）
        # 登录态通过 --user-data-dir 专属目录保存，无需恢复标签页

        # 添加无头模式参数
        if self.headless:
            cmd.extend([
                "--headless=new",
                "--disable-dev-shm-usage"
            ])

        # ===== cycle=9: QW Chrome修复 — 非headless也需要--no-sandbox =====
        # QW profile在非headless模式下Chrome启动即退出(chrome_stderr.log=0字节)，
        # --no-sandbox是Chrome在沙箱环境受限时的关键启动参数，不能仅用于headless模式
        # 注意: --enable-logging --v=1 曾在cycle=9添加但导致stderr产生"Failed to connect to MCS"
        # 触发multi_search.py的"connect"关键词误判为CDP端口问题，已移除。
        cmd.extend([
            "--no-sandbox",
        ])

        if url:
            cmd.append(url)

        try:
            # 构建干净的子进程环境：去除 PyInstaller 注入的变量，避免传给 Chrome 导致崩溃
            clean_env = os.environ.copy()
            for _var in ("_MEIPASS2", "TCL_LIBRARY", "TK_LIBRARY",
                         "PYTHONPATH", "PYTHONHOME", "LD_LIBRARY_PATH",
                         "DYLD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES"):
                clean_env.pop(_var, None)
            # 同时去除 PyInstaller 设置的 _MEIPASS（sys.frozen 场景）
            if hasattr(sys, "_MEIPASS"):
                clean_env.pop("_MEIPASS2", None)

            # === cycle=63: 抑制中文输入法弹窗阻塞 Chrome CDP 初始化 ===
            # 百度输入法(baidupinyin.exe) 在 Chrome 启动时弹出 UI 对话框，阻塞 Chrome 主线程
            # 导致 CDP WebSocket 无法及时就绪，connect_over_cdp 返回 ECONNREFUSED。
            # 策略：杀掉已知输入法进程 + 设置环境变量强制英文输入
            if platform.system() == "Windows":
                clean_env.setdefault("LANG", "en_US.UTF-8")
                clean_env.setdefault("LC_ALL", "en_US.UTF-8")
                clean_env.setdefault("PYTHONIOENCODING", "utf-8")
                # 杀掉已知中文输入法进程（不影响系统，下次手动切换输入法时会自启）
                for _ime_proc in ("baidupinyin.exe", "ImeCard.exe", "ChsIME.exe",
                                  "SogouCloud.exe", "SogouImeMgr.exe", "SogouImeWorker.exe"):
                    try:
                        subprocess.run(
                            ["taskkill", "/f", "/im", _ime_proc],
                            capture_output=True, timeout=5
                        )
                    except Exception:
                        pass

            # 启动浏览器进程
            if platform.system() == "Windows":
                # Windows: 不使用 CREATE_NEW_CONSOLE（避免弹黑窗），传入干净环境变量
                # 捕获 stderr 到日志文件用于诊断 Chrome 崩溃（如 QW CDP 连接失败）
                try:
                    chrome_stderr_path = os.path.join(user_data_dir, "chrome_stderr.log")
                    self._chrome_stderr_file = open(chrome_stderr_path, 'w', encoding='utf-8')
                except Exception:
                    self._chrome_stderr_file = None
                self.browser_process = subprocess.Popen(
                    cmd,
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=self._chrome_stderr_file or subprocess.DEVNULL,
                    env=clean_env,
                    creationflags=subprocess.DETACHED_PROCESS if hasattr(subprocess, 'DETACHED_PROCESS') else 0
                )
            elif platform.system() == "Darwin":
                # macOS: 必须通过 open 命令启动浏览器
                # 直接 subprocess.Popen(chrome_path) 会继承 PyInstaller GUI 应用的沙盒限制，
                # 导致 Chrome 无法读取系统偏好设置而崩溃 (Aw, Snap!)
                #
                # 方案：使用 open -a 配合 --args 传递 CDP 参数
                # 注意：open 命令返回的是 open 进程的 PID，不是 Chrome 的 PID
                iprint("[浏览器] macOS 模式：使用 open 命令启动（绕过沙盒限制）")

                # 从 chrome_path 提取 .app 名称
                # 例如: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" -> "Google Chrome"
                app_name = "Google Chrome"  # 默认值
                if ".app/" in self.chrome_path:
                    app_path = self.chrome_path.split(".app/")[0] + ".app"
                    app_name = os.path.basename(app_path).replace(".app", "")

                # 构建 open 命令参数
                # open -n -a "Google Chrome" --args --remote-debugging-port=9223 --user-data-dir=/path
                open_cmd = [
                    "open",
                    "-n",     # 强制启动新进程（确保 --args 生效，而非激活已有实例）
                    "-a", app_name,
                    "--args",
                    f"--remote-debugging-port={self.cdp_port}",
                    f"--user-data-dir={user_data_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-features=TranslateUI",
                    "--disable-sync",
                    "--disable-extensions",
                    "--disable-blink-features=AutomationControlled",
                    # Mac 打包环境必需的参数
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-gpu",
                    "--disable-gpu-compositing",
                    "--disable-software-rasterizer",
                    "--disable-dev-shm-usage",
                    "--disable-background-networking",
                    "--disable-default-apps",
                    "--disable-translate",
                    "--metrics-recording-only",
                    "--mute-audio",
                    # 不加 --restore-last-session，避免恢复旧标签页与新标签页冲突
                ]

                if url:
                    open_cmd.append(url)

                iprint(f"[浏览器] 执行命令: open -n -a {app_name} --args ...")
                self.browser_process = subprocess.Popen(
                    open_cmd,
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                # open 命令的 PID 不是 Chrome 的 PID，但我们保存它用于状态跟踪
                self.browser_pid = self.browser_process.pid
            else:
                # Linux: 添加必要的沙盒绕过参数
                cmd.extend([
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                ])
                self.browser_process = subprocess.Popen(
                    cmd,
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            self.browser_pid = self.browser_process.pid
            iprint(f"[浏览器] 进程PID: {self.browser_pid}")
            _lnp(f"chrome_spawned(pid={self.browser_pid})")

            # === C126: 事件驱动等待进程就绪（原 sleep(1) 死等） ===
            # 轮询 PID 是否 OS 可见，典型 <100ms。硬超时 2s 作为兜底。
            _wait_pid_t0 = _time.time()
            while _time.time() - _wait_pid_t0 < 2.0:
                if self._is_process_running(self.browser_pid):
                    break
                await asyncio.sleep(0.05)
            _lnp(f"post_spawn_wait_done(alive={self._is_process_running(self.browser_pid)})")
            if self._is_process_running(self.browser_pid):
                sys.stderr.write(f"[浏览器-DIAG] 进程 {self.browser_pid} 正在运行\n")
                sys.stderr.flush()
            else:
                sys.stderr.write(f"[浏览器-DIAG] 警告：进程 {self.browser_pid} 未运行！\n")
                sys.stderr.flush()

            # === C126: 事件驱动等待 CDP WebSocket 就绪（原 sleep(10) 死等） ===
            # 轮询 http://127.0.0.1:port/json/version 返回 200。
            # 典型 ~1s 就绪；硬超时 15s 兜底（覆盖 cycle=63 输入法阻塞等历史边缘场景）。
            # HTTP 200 比"端口 listen"严格一级，规避 cycle=63 race（端口已监听但 CDP 未就绪）。
            iprint("[浏览器] 等待 CDP WebSocket 就绪（最长 15s）...")
            import urllib.request as _urlreq
            _cdp_ready = False
            _cdp_wait_t0 = _time.time()
            while _time.time() - _cdp_wait_t0 < 15.0:
                if is_port_in_use(self.cdp_port):
                    try:
                        with _urlreq.urlopen(
                            f"http://127.0.0.1:{self.cdp_port}/json/version",
                            timeout=0.5
                        ) as _r:
                            if _r.status == 200:
                                _cdp_ready = True
                                break
                    except Exception:
                        pass
                await asyncio.sleep(0.2)
            _lnp(f"cdp_wait_done(ready={_cdp_ready},elapsed={(_time.time()-_cdp_wait_t0)*1000:.0f}ms)")

            # 诊断：检查端口是否被监听
            if is_port_in_use(self.cdp_port):
                sys.stderr.write(f"[浏览器-DIAG] 端口 {self.cdp_port} 正在监听\n")
                sys.stderr.flush()
            else:
                sys.stderr.write(f"[浏览器-DIAG] 警告：端口 {self.cdp_port} 未监听！CDP 可能未启动\n")
                sys.stderr.flush()
            _lnp(f"port_check_done(listening={is_port_in_use(self.cdp_port)})")

            # 通过playwright连接
            sys.stderr.write(f"[浏览器-DIAG] 启动 Playwright...\n")
            sys.stderr.flush()
            from playwright.async_api import async_playwright
            self.playwright = await async_playwright().start()
            sys.stderr.write(f"[浏览器-DIAG] Playwright 启动成功，尝试连接 CDP...\n")
            sys.stderr.flush()
            _lnp("playwright_started")

            # 尝试多次连接，增加等待时间
            max_retries = 10
            for i in range(max_retries):
                try:
                    iprint(f"[浏览器] 连接尝试 {i+1}/{max_retries}...")
                    self.browser = await self.playwright.chromium.connect_over_cdp(
                        f"http://127.0.0.1:{self.cdp_port}"
                    )
                    iprint(f"[浏览器] 第{i+1}次连接成功")
                    _lnp(f"cdp_connected(attempt={i+1})")
                    break
                except Exception as e:
                    if i < max_retries - 1:
                        iprint(f"[浏览器] 连接失败: {e}")
                        iprint(f"[浏览器] 等待后重试 (3秒)...")
                        await asyncio.sleep(3)
                    else:
                        raise e
            
            # 检查是否成功连接
            if not self.browser:
                raise Exception("无法连接到浏览器")
            
            # 获取context和page
            self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
            _lnp("context_page_ready")

            # 验证页面是否可用
            try:
                await self.page.evaluate('1')
                iprint("[浏览器] 页面验证成功")
            except Exception as e:
                iprint(f"[浏览器] 页面验证失败: {e}")
                self.page = await self.context.new_page()
            _lnp("page_validated")

            # 保存状态
            self.save_state()
            iprint("[浏览器] 新浏览器启动并连接成功")
            _lnp("launch_new_exit_ok")
            return True
            
        except Exception as e:
            import traceback
            sys.stderr.write(f"[浏览器-DIAG] 异常: {type(e).__name__}: {e}\n")
            sys.stderr.write(f"[浏览器-DIAG] 堆栈:\n{traceback.format_exc()}\n")
            sys.stderr.flush()
            iprint(f"[浏览器] 启动失败: {e}")
            # 如果启动失败，清理所有资源
            await self._cleanup_playwright()
            if self.browser_process:
                try:
                    self.browser_process.terminate()
                    self.browser_process = None
                except:
                    pass
            # === cycle=7: 深度清理重试 — 解决 QW 等平台 profile 损坏导致 CDP 端口永不绑定的问题
            # === cycle=63: 修复 race condition — 端口已监听时说明 Chrome 进程活着，不删 profile ===
            if not getattr(self, '_launch_deep_clean_retried', False):
                self._launch_deep_clean_retried = True
                user_data_dir = os.path.abspath(self.debug_dir) if self.debug_dir else os.path.abspath("./chrome_data")
                # 端口已监听但 CDP 连不上 → 大概率是输入法弹窗阻塞 CDP 初始化，非 profile 损坏
                if is_port_in_use(self.cdp_port):
                    iprint(f"[浏览器] 端口 {self.cdp_port} 已监听但 CDP 未就绪，等待后重试连接...")
                    await asyncio.sleep(5)
                    try:
                        self.browser = await self.playwright.chromium.connect_over_cdp(
                            f"http://127.0.0.1:{self.cdp_port}"
                        )
                        iprint(f"[浏览器] 等待后连接成功")
                        self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
                        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
                        await self.page.evaluate('1')
                        self.save_state()
                        iprint("[浏览器] 新浏览器启动并连接成功")
                        return True
                    except Exception as wait_e:
                        iprint(f"[浏览器] 等待后仍连接失败: {wait_e}，执行深清理重试...")
                iprint(f"[浏览器] CDP连接失败，尝试深度清理用户数据目录后重试...")
                import shutil
                try:
                    shutil.rmtree(user_data_dir)
                    iprint(f"[浏览器] 已深度清理用户数据目录: {user_data_dir}")
                except Exception as ce:
                    iprint(f"[浏览器] 深度清理失败: {ce}")
                os.makedirs(user_data_dir, exist_ok=True)
                iprint(f"[浏览器] 已重建用户数据目录，重新启动...")
                return await self.launch_new(url)
            # ===== cycle=9: QW Chrome崩溃 — Playwright 原生启动回退 =====
            # 若 subprocess.Popen + CDP connect_over_cdp 连续失败（包括深度清理重试），
            # 改用 Playwright 原生 launch_persistent_context 管理 Chrome 进程。
            # 此方法绕过 subprocess 环境问题和 CDP 端口绑定问题，
            # 因为在 QW 平台下 chrome_stderr.log=0 字节意味着 Chrome 从未启动过。
            iprint(f"[浏览器] ⚠️ 深度清理重试仍失败，尝试 Playwright 原生启动回退...")
            try:
                from playwright.async_api import async_playwright as _pw_api
                _pw = await _pw_api().start()
                user_data_dir = os.path.abspath(self.debug_dir) if self.debug_dir else os.path.abspath("./chrome_data")
                # 使用 launch_persistent_context 让 Playwright 管理 Chrome 生命周期
                _ctx = await _pw.chromium.launch_persistent_context(
                    user_data_dir,
                    headless=self.headless,
                    args=[
                        f"--remote-debugging-port={self.cdp_port}",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-extensions",
                        "--disable-sync",
                        "--disable-gpu",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                    ],
                    handle_sigint=False,
                    handle_sigterm=False,
                    handle_sighup=False,
                )
                self.playwright = _pw
                self.context = _ctx
                self.page = _ctx.pages[0] if _ctx.pages else await _ctx.new_page()
                self.browser = _ctx.browser
                iprint(f"[浏览器] ✅ Playwright 原生启动回退成功")
                return True
            except Exception as pw_e:
                iprint(f"[浏览器] ❌ Playwright 原生启动回退也失败: {pw_e}")
            return False
        
    async def ensure_page(self):
        """确保有可用的页面"""
        if not self.browser:
            return False
        
        self.context = self.browser.contexts[0] if self.browser.contexts else None
        if not self.context:
            self.context = await self.browser.new_context()
        
        self.page = self.context.pages[0] if self.context.pages else None
        if not self.page:
            self.page = await self.context.new_page()
        
        return True
    
    async def close(self, keep_browser=True):
        """关闭连接，可选择是否保留浏览器

        Args:
            keep_browser: True=断开连接但保留浏览器进程（保持登录态）；
                         False=完全关闭浏览器进程
        """
        if self.playwright:
            if keep_browser:
                # 在断开连接前，确保 Chrome 有时间将数据写入磁盘
                # 特别是 cookie 和 session storage
                try:
                    if self.page:
                        # 触发一次页面交互，确保 Chrome 刷新内存中的数据到磁盘
                        await self.page.evaluate("() => { if (document.hidden) document.body.click(); }")
                        # 短暂等待让 Chrome 完成数据写入
                        import asyncio
                        await asyncio.sleep(1)
                except Exception:
                    pass
                await self.playwright.stop()
                iprint("[浏览器] 已断开连接，浏览器进程继续运行")
            else:
                await self._cleanup_playwright()
                if self.browser_process:
                    try:
                        self.browser_process.terminate()
                        self.browser_process = None
                    except:
                        pass
                if self.state_file and os.path.exists(self.state_file):
                    os.remove(self.state_file)
                iprint("[浏览器] 浏览器已关闭")

        # 清理所有引用，防止下次启动时的问题
        self.browser = None
        self.context = None
        self.page = None
        self.browser_process = None
        self.playwright = None

        # 关闭 Chrome stderr 日志文件（Windows）
        if hasattr(self, '_chrome_stderr_file') and self._chrome_stderr_file:
            try:
                self._chrome_stderr_file.close()
            except Exception:
                pass
            self._chrome_stderr_file = None

    async def reconnect_with_timeout(self, max_retries=3):
        """Chrome 断连后尝试重连，最多重试指定次数

        Args:
            max_retries: 最大重试次数，默认3次
        """
        from playwright.async_api import async_playwright

        start = time.time()
        iprint(f"⚠️  浏览器连接断开，正在尝试重连（最多 {max_retries} 次）...")

        for attempt in range(1, max_retries + 1):
            elapsed = int(time.time() - start)
            iprint(f"  重连尝试 #{attempt}/{max_retries}（已用时 {elapsed}s）...")

            await self._cleanup_playwright()

            # 尝试1: 通过已有 CDP 端口重连
            if self.cdp_port:
                try:
                    self.playwright = await async_playwright().start()
                    self.browser = await self.playwright.chromium.connect_over_cdp(
                        f"http://127.0.0.1:{self.cdp_port}", timeout=10000)
                    self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
                    self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
                    iprint(f"  ✅ 重连成功！（第{attempt}次尝试，耗时 {int(time.time() - start)}s）")
                    return True
                except:
                    await self._cleanup_playwright()

            # 尝试2: 从状态文件恢复
            if self.load_state() and self.cdp_port:
                try:
                    self.playwright = await async_playwright().start()
                    self.browser = await self.playwright.chromium.connect_over_cdp(
                        f"http://127.0.0.1:{self.cdp_port}", timeout=10000)
                    self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
                    self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
                    iprint(f"  ✅ 通过状态文件重连成功！（第{attempt}次尝试，耗时 {int(time.time() - start)}s）")
                    return True
                except:
                    await self._cleanup_playwright()

            if attempt < max_retries:
                await asyncio.sleep(10)

        iprint(f"❌ 重连失败（已尝试{max_retries}次），程序将自动退出。")
        return False

    async def minimize_window(self):
        """最小化浏览器窗口到任务栏（登录成功后隐藏窗口）"""
        if not self.page:
            return False

        try:
            # 使用 Win32 API 最小化窗口
            import ctypes
            import ctypes.wintypes

            # 获取窗口句柄
            # 通过 CDP 获取窗口 ID
            cdp = await self.page.context.new_cdp_session(self.page)

            # 获取所有窗口
            targets = await cdp.send('Target.getTargets')
            window_id = None

            for target in targets.get('targetInfos', []):
                if target.get('type') == 'page' and target.get('url'):
                    window_id = target.get('targetId')
                    break

            if window_id:
                # 使用 Browser.setWindowBounds 最小化到任务栏
                try:
                    await cdp.send('Browser.setWindowBounds', {
                        'windowId': int(window_id[:8], 16) if len(window_id) >= 8 else 1,
                        'bounds': {'windowState': 'minimized'}
                    })
                    iprint("[浏览器] 窗口已最小化到任务栏")
                    return True
                except Exception as e:
                    iprint(f"[浏览器] CDP最小化失败: {e}，尝试备用方案...")

            # 备用方案：使用 Win32 API 最小化到任务栏
            try:
                user32 = ctypes.windll.user32

                # 查找 Chrome 窗口（通过进程ID）
                found_hwnd = None

                def enum_windows_callback(hwnd, pid):
                    nonlocal found_hwnd
                    window_pid = ctypes.wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
                    if window_pid.value == pid:
                        if user32.IsWindowVisible(hwnd):
                            found_hwnd = hwnd
                            return False  # 停止枚举
                    return True

                # 枚举窗口找到属于我们进程的窗口
                WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
                user32.EnumWindows(WNDENUMPROC(enum_windows_callback), self.browser_pid)

                if found_hwnd:
                    # SW_MINIMIZE = 6
                    user32.ShowWindow(found_hwnd, 6)
                    iprint("[浏览器] 窗口已最小化到任务栏(Win32)")
                    return True
                else:
                    iprint("[浏览器] 未找到窗口句柄")
                    return False

            except Exception as e2:
                iprint(f"[浏览器] Win32最小化失败: {e2}")
                return False

        except Exception as e:
            iprint(f"[浏览器] 最小化窗口失败: {e}")
            return False
    
    async def take_screenshot(self, name="error"):
        """截图（用于错误调试）"""
        if not self.page or not self.screenshot_on_error:
            return None
        
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = os.path.join(self.screenshot_dir, f"{name}_{timestamp}.png")
            await self.page.screenshot(path=filename, full_page=True)
            iprint(f"[截图] 已保存: {filename}")
            return filename
        except Exception as e:
            iprint(f"[截图] 失败: {e}")
            return None


# ==================== UI工具函数 ====================

async def highlight_element_with_index(page, element, index, color='blue', duration=2):
    """高亮显示元素并显示序号"""
    if not element:
        return
    
    try:
        box = await element.bounding_box()
        if box:
            dprint(f"    元素 [{index}] 位置: ({box['x']:.0f}, {box['y']:.0f}) 大小: {box['width']:.0f}x{box['height']:.0f}")
        
        await element.evaluate(f"""
            (el, idx) => {{
                if (!el._originalStyles) {{
                    el._originalStyles = {{
                        outline: el.style.outline,
                        boxShadow: el.style.boxShadow,
                        position: el.style.position,
                        zIndex: el.style.zIndex
                    }};
                }}
                
                el.style.outline = '3px solid {color}';
                el.style.boxShadow = '0 0 15px {color}';
                el.style.position = 'relative';
                el.style.zIndex = '9999';
                
                const oldLabel = document.getElementById('highlight-label-' + idx);
                if (oldLabel) oldLabel.remove();
                
                const label = document.createElement('div');
                label.id = 'highlight-label-' + idx;
                label.textContent = '[' + idx + ']';
                label.style.position = 'absolute';
                label.style.top = '-25px';
                label.style.left = '0';
                label.style.backgroundColor = '{color}';
                label.style.color = 'white';
                label.style.padding = '2px 8px';
                label.style.borderRadius = '4px';
                label.style.fontSize = '14px';
                label.style.fontWeight = 'bold';
                label.style.zIndex = '10000';
                label.style.boxShadow = '0 2px 5px rgba(0,0,0,0.3)';
                el.appendChild(label);
                
                el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
            }}
        """, index)
        
        await asyncio.sleep(duration)
        
        await element.evaluate("""
            el => {
                if (el._originalStyles) {
                    el.style.outline = el._originalStyles.outline;
                    el.style.boxShadow = el._originalStyles.boxShadow;
                } else {
                    el.style.outline = '';
                    el.style.boxShadow = '';
                }
            }
        """)
        
    except Exception as e:
        dprint(f"    高亮失败: {e}")


async def clear_all_highlights(page):
    """清除所有高亮标签"""
    try:
        await page.evaluate("""
            () => {
                const labels = document.querySelectorAll('[id^="highlight-label-"]');
                labels.forEach(label => label.remove());
            }
        """)
    except:
        pass


async def print_element_info(element, name="元素"):
    """打印元素的详细信息"""
    if not DEBUG:
        return
    
    try:
        info = await element.evaluate("""el => {
            const rect = el.getBoundingClientRect();
            return {
                tag: el.tagName,
                id: el.id,
                class: el.className,
                type: el.getAttribute('type'),
                name: el.getAttribute('name'),
                value: el.value,
                text: el.textContent?.trim().substring(0, 100),
                title: el.getAttribute('title'),
                aria_label: el.getAttribute('aria-label'),
                placeholder: el.getAttribute('placeholder'),
                isContentEditable: el.isContentEditable,
                rect: {
                    top: rect.top,
                    left: rect.left,
                    width: rect.width,
                    height: rect.height
                }
            };
        }""")
        
        dprint(f"\n  === {name} 详细信息 ===")
        for key, value in info.items():
            if key != 'rect' and value:
                dprint(f"    {key}: {value}")
        dprint(f"    位置: ({info['rect']['left']:.0f}, {info['rect']['top']:.0f})")
    except Exception as e:
        dprint(f"    获取元素信息失败: {e}")


async def get_element_info(element):
    """获取元素的详细信息（返回字典）"""
    try:
        info = await element.evaluate("""el => {
            const rect = el.getBoundingClientRect();
            return {
                tag: el.tagName,
                id: el.id,
                class: el.className,
                type: el.getAttribute('type'),
                name: el.getAttribute('name'),
                value: el.value,
                text: el.textContent?.trim().substring(0, 100),
                title: el.getAttribute('title'),
                aria_label: el.getAttribute('aria-label'),
                placeholder: el.getAttribute('placeholder'),
                isContentEditable: el.isContentEditable,
                rect: {
                    top: rect.top,
                    left: rect.left,
                    width: rect.width,
                    height: rect.height
                }
            };
        }""")
        return info
    except:
        return None

async def get_selector_for_element(page, element):
    """
    为元素生成一个可靠的选择器
    增强版：添加了完整的错误处理和空值检查
    """
    if not element:
        dprint("  [警告] get_selector_for_element 收到空元素")
        return "body"
    
    try:
        # 先检查元素是否仍然有效
        is_valid = await page.evaluate('''(el) => {
            try {
                return el && el.nodeType === 1 && el.isConnected;
            } catch (e) {
                return false;
            }
        }''', element)
        
        if not is_valid:
            dprint("  [警告] 元素已失效")
            return "body"
        
        selector = await page.evaluate('''(el) => {
            try {
                // 优先使用id
                if (el.id && el.id.trim()) {
                    return '#' + el.id;
                }
                
                // 其次使用稳定的class组合
                if (el.classList && el.classList.length > 0) {
                    const classes = Array.from(el.classList)
                        .filter(cls => cls && typeof cls === 'string' && cls.length > 2 && !/\\d{4,}/.test(cls));
                    if (classes.length > 0) {
                        return '.' + classes.join('.');
                    }
                }
                
                // 生成XPath（简化版）
                function getXPath(element) {
                    if (!element || !element.parentNode) return '';
                    if (element.id) return '//*[@id="' + element.id + '"]';
                    if (element === document.body) return '/html/body';
                    
                    let ix = 0;
                    const siblings = element.parentNode.children;
                    for (let i = 0; i < siblings.length; i++) {
                        const sibling = siblings[i];
                        if (sibling === element) {
                            const parentXPath = getXPath(element.parentNode);
                            return parentXPath + '/' + element.tagName.toLowerCase() + '[' + (ix + 1) + ']';
                        }
                        if (sibling.nodeType === 1 && sibling.tagName === element.tagName) ix++;
                    }
                    return getXPath(element.parentNode) + '/' + element.tagName.toLowerCase() + '[' + (ix + 1) + ']';
                }
                
                const xpath = getXPath(el);
                return xpath || 'body';
                
            } catch (e) {
                return 'body';
            }
        }''', element)
        
        return selector if selector and selector != 'undefined' else 'body'
        
    except Exception as e:
        dprint(f"  [警告] 生成选择器失败: {e}")
        return "body"

async def analyze_page(page, context="", debug=False):
    """分析页面状态"""
    if not debug:
        return
    
    dprint(f"\n[页面分析] {context}")
    try:
        title = await page.title()
        dprint(f"  标题: {title}")
        url = page.url
        dprint(f"  URL: {url}")
        
        input_cnt = await page.evaluate(
            "document.querySelectorAll('input:not([type=hidden]), textarea').length"
        )
        dprint(f"  可见输入框数量: {input_cnt}")
    except:
        pass


# ==================== Playwright 内置等待工具函数 ====================

async def wait_for_any_selector(page, selectors, timeout=5000, state='visible'):
    """
    等待任意一个选择器出现（并行等待）
    返回: (element, matched_selector) 或 (None, None)
    """
    async def wait_for_one(selector):
        try:
            await page.wait_for_selector(selector, state=state, timeout=timeout)
            return await page.query_selector(selector), selector
        except:
            return None, None

    # 并行等待所有选择器
    import asyncio
    tasks = [asyncio.create_task(wait_for_one(s)) for s in selectors]

    # 返回第一个成功的结果
    for coro in asyncio.as_completed(tasks):
        elem, selector = await coro
        if elem:
            # 取消其他任务
            for t in tasks:
                if not t.done():
                    t.cancel()
            return elem, selector

    return None, None


# ==================== 优化4: 并行元素查找 ====================

async def find_first_available(page, selectors, validator_func=None, timeout=5000):
    """
    并行查找多个选择器，返回第一个找到的有效元素

    参数:
        page: Playwright page 对象
        selectors: 选择器列表
        validator_func: 可选的验证函数，签名为 async (element) -> bool
        timeout: 每个选择器的超时时间（毫秒）

    返回: (element, matched_selector) 或 (None, None)
    """
    import asyncio

    async def try_selector(selector):
        try:
            # 尝试查找元素
            element = await page.query_selector(selector)
            if element and await element.is_visible(timeout=500):
                # 如果有验证函数，进行验证
                if validator_func:
                    is_valid = await validator_func(element)
                    if is_valid:
                        return element, selector
                else:
                    return element, selector
        except:
            pass
        return None, None

    # 并行尝试所有选择器
    tasks = [asyncio.create_task(try_selector(s)) for s in selectors]

    # 返回第一个成功的结果
    for coro in asyncio.as_completed(tasks):
        elem, selector = await coro
        if elem:
            # 取消其他任务
            for t in tasks:
                if not t.done():
                    t.cancel()
            dprint(f"  [并行查找] 命中选择器: {selector}")
            return elem, selector

    return None, None


async def find_all_parallel(page, selectors):
    """
    并行查找所有选择器，返回所有找到的元素（去重）

    参数:
        page: Playwright page 对象
        selectors: 选择器列表

    返回: 元素列表
    """
    import asyncio

    async def query_selector(selector):
        try:
            elements = await page.locator(selector).all()
            return elements
        except:
            return []

    # 并行查询所有选择器
    tasks = [asyncio.create_task(query_selector(s)) for s in selectors]
    results = await asyncio.gather(*tasks)

    # 去重（使用元素句柄的哈希）
    seen = set()
    unique_elements = []
    for elements in results:
        for elem in elements:
            elem_id = id(elem)
            if elem_id not in seen:
                seen.add(elem_id)
                unique_elements.append(elem)

    return unique_elements


# ==================== 优化5: 智能选择器优先级 ====================

class SelectorPriorityManager:
    """
    选择器优先级管理器
    记录选择器的历史成功率，动态调整优先级
    """

    def __init__(self, name, history_manager=None):
        self.name = name
        self.history_manager = history_manager
        self.selector_stats = {}  # {selector: {success: int, fail: int, last_used: timestamp}}
        self._load_stats()

    def _load_stats(self):
        """从历史记录加载统计"""
        if self.history_manager and hasattr(self.history_manager, 'history'):
            for record in self.history_manager.history:
                metadata = record.get('metadata', {})
                selector = metadata.get('selector')
                if selector:
                    self.selector_stats[selector] = {
                        'success': self.selector_stats.get(selector, {}).get('success', 0) + 1,
                        'fail': 0,
                        'last_used': record.get('timestamp', 0)
                    }

    def record_success(self, selector):
        """记录选择器成功"""
        if selector not in self.selector_stats:
            self.selector_stats[selector] = {'success': 0, 'fail': 0, 'last_used': 0}
        self.selector_stats[selector]['success'] += 1
        self.selector_stats[selector]['last_used'] = time.time()
        dprint(f"  [选择器优先级] {selector} 成功，累计: {self.selector_stats[selector]['success']}")

    def record_fail(self, selector):
        """记录选择器失败"""
        if selector not in self.selector_stats:
            self.selector_stats[selector] = {'success': 0, 'fail': 0, 'last_used': 0}
        self.selector_stats[selector]['fail'] += 1
        dprint(f"  [选择器优先级] {selector} 失败，累计: {self.selector_stats[selector]['fail']}")

    def get_success_rate(self, selector):
        """获取选择器成功率"""
        if selector not in self.selector_stats:
            return 0.5  # 未知选择器默认中等优先级
        stats = self.selector_stats[selector]
        total = stats['success'] + stats['fail']
        if total == 0:
            return 0.5
        return stats['success'] / total

    def sort_selectors_by_priority(self, selectors):
        """
        按优先级排序选择器

        优先级规则:
        1. 成功率高的优先
        2. 最近使用过的优先
        3. 未知选择器保持原顺序
        """
        def priority_score(selector):
            rate = self.get_success_rate(selector)
            stats = self.selector_stats.get(selector, {})
            recency = stats.get('last_used', 0)

            # 成功率权重 70%，最近使用权重 30%
            score = rate * 0.7 + min(recency / (time.time() + 1), 1) * 0.3
            return score

        # 分离已知和未知选择器
        known = [s for s in selectors if s in self.selector_stats]
        unknown = [s for s in selectors if s not in self.selector_stats]

        # 已知选择器按优先级排序
        known.sort(key=priority_score, reverse=True)

        # 返回：已知（按优先级）+ 未知（保持原顺序）
        return known + unknown

    def get_best_selector(self, selectors):
        """获取最佳选择器"""
        sorted_selectors = self.sort_selectors_by_priority(selectors)
        return sorted_selectors[0] if sorted_selectors else None


# ==================== 优化6: 预加载管理器 ====================

class PreloadManager:
    """
    元素预加载管理器
    在等待期间预加载常用元素，减少后续查找时间
    """

    def __init__(self, page):
        self.page = page
        self.preloaded_elements = {}  # {name: element}
        self.preload_tasks = []
        self._closed = False

    async def preload_selectors(self, name_selector_pairs):
        """
        并行预加载多个选择器

        参数:
            name_selector_pairs: [(name, selector), ...] 列表
        """
        import asyncio

        if self._closed:
            return

        async def preload_one(name, selector):
            try:
                element = await self.page.query_selector(selector)
                if element and await element.is_visible(timeout=1000):
                    self.preloaded_elements[name] = element
                    dprint(f"  [预加载] {name}: 成功")
                else:
                    dprint(f"  [预加载] {name}: 元素不可见")
            except Exception as e:
                dprint(f"  [预加载] {name}: 失败 - {e}")

        # 并行预加载
        tasks = [asyncio.create_task(preload_one(name, selector))
                 for name, selector in name_selector_pairs]
        self.preload_tasks.extend(tasks)

        try:
            await asyncio.gather(*tasks, return_exceptions=True)
        except:
            pass

    async def get_preloaded(self, name):
        """获取预加载的元素"""
        element = self.preloaded_elements.get(name)
        if element:
            try:
                # 验证元素仍然有效
                is_connected = await self.page.evaluate("el => el.isConnected", element)
                if is_connected:
                    return element
            except:
                pass
            # 元素失效，从缓存移除
            del self.preloaded_elements[name]
        return None

    def clear(self):
        """清除预加载缓存"""
        self.preloaded_elements.clear()
        for task in self.preload_tasks:
            if not task.done():
                task.cancel()
        self.preload_tasks.clear()

    def close(self):
        """关闭预加载器"""
        self._closed = True
        self.clear()


async def wait_for_content_stable(page, timeout=300, stable_duration=3):
    """
    等待页面内容稳定（使用 MutationObserver + 时间间隔判断）

    参数:
        stable_duration: 内容不变持续时间（秒），默认3秒
    """
    import asyncio

    try:
        # 设置 MutationObserver（使用时间间隔判断稳定）
        await page.evaluate(f"""
            window.__contentStable = false;
            window.__lastContentLength = document.body.innerText.length;
            window.__lastChangeTime = Date.now();
            window.__stableDuration = {stable_duration * 1000};  // 转换为毫秒

            if (window.__observer) window.__observer.disconnect();

            window.__observer = new MutationObserver(() => {{
                const currentLength = document.body.innerText.length;
                if (currentLength !== window.__lastContentLength) {{
                    window.__lastContentLength = currentLength;
                    window.__lastChangeTime = Date.now();  // 内容变化，重置时间
                }}
                // 检查是否已经稳定足够长时间
                const stableTime = Date.now() - window.__lastChangeTime;
                if (stableTime >= window.__stableDuration) {{
                    window.__contentStable = true;
                }}
            }});
            window.__observer.observe(document.body, {{
                childList: true,
                subtree: true,
                characterData: true
            }});
        """)

        # 重置起始时间
        await page.evaluate("window.__lastChangeTime = Date.now(); window.__contentStable = false;")

        # 等待稳定（内容不变超过 stable_duration 秒）
        await page.wait_for_function(
            """() => {
                const stableTime = Date.now() - window.__lastChangeTime;
                return window.__contentStable || stableTime >= window.__stableDuration;
            }""",
            timeout=timeout * 1000
        )

        # 清理
        await page.evaluate("if (window.__observer) window.__observer.disconnect();")
        return True

    except Exception as e:
        # 清理
        try:
            await page.evaluate("if (window.__observer) window.__observer.disconnect();")
        except:
            pass
        return False


# ==================== 导出所有公开接口 ====================

__all__ = [
    'BrowserManager',
    'HistoryManager',
    'BaseElementFinder',
    'highlight_element_with_index',
    'clear_all_highlights',
    'print_element_info',
    'get_element_info',
    'get_selector_for_element',
    'analyze_page',
    'set_debug',
    'wait_for_any_selector',
    'wait_for_content_stable',
    # 优化4: 并行元素查找
    'find_first_available',
    'find_all_parallel',
    # 优化5: 智能选择器优先级
    'SelectorPriorityManager',
    # 优化6: 预加载管理器
    'PreloadManager',
]