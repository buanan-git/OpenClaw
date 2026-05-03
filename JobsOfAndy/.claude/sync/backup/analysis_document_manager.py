#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分析文档管理器

功能：
1. 管理log-analysis.md文档的追加和分割
2. 自动处理100K文件大小限制
3. 创建和维护索引文件
4. 与Claude实例优化循环集成
5. 支持历史对比和回退

设计原则：
- 不修改历史报告（只追加）
- 当文件超过100K时自动分割
- 创建索引文件记录所有分割文件
- 保持现有报告格式兼容
"""

import os
import sys
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import hashlib

class AnalysisDocumentManager:
    """分析文档管理器"""

    # 文件大小限制（字节）
    MAX_FILE_SIZE = 100 * 1024  # 100KB

    def __init__(self, base_dir: str = None):
        """
        初始化管理器

        Args:
            base_dir: 基础目录，默认为MultiLLMSearch目录
        """
        if base_dir:
            self.base_dir = Path(base_dir)
        else:
            # 默认基础目录
            self.base_dir = Path("/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch")

        # 关键目录
        self.release_log_dir = self.base_dir / "releaseLog"
        self.logs_dir = self.base_dir / "logs"
        self.sync_dir = self.base_dir.parent / ".claude" / "sync"

        # 确保目录存在
        self.release_log_dir.mkdir(exist_ok=True)
        self.sync_dir.mkdir(exist_ok=True)

        # 主分析文档
        self.main_doc = self.release_log_dir / "log-analysis.md"
        self.index_file = self.release_log_dir / "log-analysis-index.md"

        # 缓存
        self._document_cache = {}
        self._index_cache = None

    def get_next_report_number(self) -> int:
        """
        获取下一个报告编号

        Returns:
            下一个报告编号（从1开始）
        """
        # 从索引文件获取
        index = self.load_index()
        if index and "reports" in index:
            reports = index["reports"]
            if reports:
                # 找到最大编号
                max_num = 0
                for report in reports:
                    match = re.search(r'报告\s*#(\d+)', report.get("title", ""))
                    if match:
                        num = int(match.group(1))
                        if num > max_num:
                            max_num = num
                return max_num + 1

        # 从主文档解析
        if self.main_doc.exists():
            content = self.main_doc.read_text(encoding='utf-8')
            # 查找所有报告标题
            pattern = r'###\s*报告\s*#(\d+)'
            matches = re.findall(pattern, content)
            if matches:
                numbers = [int(m) for m in matches]
                return max(numbers) + 1

        # 默认从1开始
        return 1

    def load_index(self) -> Dict[str, Any]:
        """
        加载索引文件

        Returns:
            索引数据
        """
        if self._index_cache is not None:
            return self._index_cache

        if not self.index_file.exists():
            # 创建初始索引
            index = {
                "version": "1.0",
                "created_at": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
                "documents": [
                    {
                        "file": "log-analysis.md",
                        "title": "主分析文档",
                        "size": 0,
                        "report_range": "1-?",
                        "created_at": datetime.now().isoformat(),
                        "is_active": True
                    }
                ],
                "reports": [],
                "settings": {
                    "max_file_size": self.MAX_FILE_SIZE,
                    "split_strategy": "size_based",
                    "maintain_history": True
                }
            }

            # 如果主文档存在，更新信息
            if self.main_doc.exists():
                size = self.main_doc.stat().st_size
                index["documents"][0]["size"] = size

                # 解析报告范围
                reports = self._parse_reports_from_file(self.main_doc)
                if reports:
                    report_nums = []
                    for report in reports:
                        match = re.search(r'报告\s*#(\d+)', report.get("title", ""))
                        if match:
                            report_nums.append(int(match.group(1)))

                    if report_nums:
                        index["documents"][0]["report_range"] = f"{min(report_nums)}-{max(report_nums)}"
                        index["reports"] = reports

            self._index_cache = index
            self._save_index(index)
            return index

        try:
            with open(self.index_file, 'r', encoding='utf-8') as f:
                content = f.read()

            # 尝试解析为JSON
            if content.strip().startswith('{'):
                index = json.loads(content)
            else:
                # 旧格式，重新创建
                index = self._create_new_index()

            self._index_cache = index
            return index

        except Exception as e:
            print(f"加载索引文件失败: {e}")
            index = self._create_new_index()
            self._index_cache = index
            return index

    def _create_new_index(self) -> Dict[str, Any]:
        """创建新索引"""
        return {
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "last_updated": datetime.now().isoformat(),
            "documents": [],
            "reports": [],
            "settings": {
                "max_file_size": self.MAX_FILE_SIZE,
                "split_strategy": "size_based",
                "maintain_history": True
            }
        }

    def _save_index(self, index: Dict[str, Any]) -> bool:
        """
        保存索引文件

        Args:
            index: 索引数据

        Returns:
            是否成功
        """
        try:
            index["last_updated"] = datetime.now().isoformat()

            with open(self.index_file, 'w', encoding='utf-8') as f:
                json.dump(index, f, indent=2, ensure_ascii=False)

            self._index_cache = index
            return True

        except Exception as e:
            print(f"保存索引文件失败: {e}")
            return False

    def _parse_reports_from_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """
        从文件解析报告信息

        Args:
            file_path: 文件路径

        Returns:
            报告列表
        """
        if not file_path.exists():
            return []

        try:
            content = file_path.read_text(encoding='utf-8')

            # 查找所有报告
            reports = []

            # 报告标题模式
            title_pattern = r'###\s*报告\s*#(\d+)[^\n]*\n+(.*?)(?=###\s*报告\s*#|\Z)'

            for match in re.finditer(title_pattern, content, re.DOTALL):
                report_num = int(match.group(1))
                report_content = match.group(2).strip()

                # 提取基本信息
                report_info = {
                    "number": report_num,
                    "title": f"报告 #{report_num}",
                    "file": file_path.name,
                    "content_preview": report_content[:500] + "..." if len(report_content) > 500 else report_content,
                    "size": len(report_content),
                    "hash": hashlib.md5(report_content.encode()).hexdigest()[:16]
                }

                # 尝试提取时间戳
                time_match = re.search(r'(\d{4}-\d{2}-\d{2}[^\n]*)', report_content[:200])
                if time_match:
                    report_info["timestamp"] = time_match.group(1)

                # 尝试提取log文件
                log_match = re.search(r'log[^\n]*[:：]\s*([^\s]+\.log)', report_content[:500])
                if log_match:
                    report_info["log_file"] = log_match.group(1)

                reports.append(report_info)

            return reports

        except Exception as e:
            print(f"解析报告失败 {file_path}: {e}")
            return []

    def check_file_size(self, file_path: Path = None) -> Tuple[bool, int]:
        """
        检查文件大小

        Args:
            file_path: 文件路径，None时检查主文档

        Returns:
            (是否需要分割, 当前大小)
        """
        if file_path is None:
            file_path = self.main_doc

        if not file_path.exists():
            return False, 0

        size = file_path.stat().st_size
        need_split = size > self.MAX_FILE_SIZE

        return need_split, size

    def split_document(self) -> Optional[Path]:
        """
        分割文档

        Returns:
            新创建的文档路径，None表示不需要分割或失败
        """
        need_split, size = self.check_file_size()

        if not need_split:
            print(f"文档大小 {size/1024:.1f}KB，未超过 {self.MAX_FILE_SIZE/1024}KB 限制，无需分割")
            return None

        print(f"文档大小 {size/1024:.1f}KB，超过 {self.MAX_FILE_SIZE/1024}KB 限制，开始分割...")

        try:
            content = self.main_doc.read_text(encoding='utf-8')

            # 查找"历次 Log 分析报告"部分
            report_section_pattern = r'(##\s*七、历次 Log 分析报告.*?)(?=##\s*八、|\Z)'
            report_section_match = re.search(report_section_pattern, content, re.DOTALL)

            if not report_section_match:
                print("未找到'历次 Log 分析报告'部分")
                return None

            report_section = report_section_match.group(1)

            # 在报告部分中查找报告
            report_pattern = r'(###\s*报告\s*#\d+.*?)(?=###\s*报告\s*#|\Z)'
            reports = list(re.finditer(report_pattern, report_section, re.DOTALL))

            if len(reports) <= 1:
                print(f"报告数量不足 ({len(reports)})，无法分割")
                return None

            # 计算中点（尝试均匀分割）
            mid_point = len(reports) // 2

            # 创建新文档
            new_doc_num = len(self._get_document_files()) + 1
            new_doc_name = f"log-analysis-part{new_doc_num}.md"
            new_doc_path = self.release_log_dir / new_doc_name

            # 构建新文档内容
            new_content = []

            # 添加标题和说明
            new_content.append(f"# MultiLLMSearch — Log Analysis & Baseline (Part {new_doc_num})")
            new_content.append("")
            new_content.append("> **本文件是主分析文档的分割部分**")
            new_content.append("> - 原始文档: `log-analysis.md`")
            new_content.append("> - 分割时间: " + datetime.now().isoformat())
            new_content.append("> - 报告范围: 见索引文件")
            new_content.append("")
            new_content.append("---")
            new_content.append("")

            # 添加报告部分标题
            new_content.append("## 历次 Log 分析报告 (续)")
            new_content.append("")
            new_content.append("---")
            new_content.append("")

            # 添加后半部分报告
            for i in range(mid_point, len(reports)):
                report_content = reports[i].group(1).strip()
                new_content.append(report_content)
                new_content.append("")

            # 写入新文档
            new_doc_path.write_text("\n".join(new_content), encoding='utf-8')

            # 更新主文档（移除已分割的报告）
            # 重建主文档内容
            main_content_parts = []

            # 报告部分之前的内容
            before_reports = content[:report_section_match.start(1)]
            main_content_parts.append(before_reports.rstrip())

            # 报告部分标题
            main_content_parts.append("## 七、历次 Log 分析报告")
            main_content_parts.append("")
            main_content_parts.append("---")
            main_content_parts.append("")

            # 添加前半部分报告
            for i in range(mid_point):
                report_content = reports[i].group(1).strip()
                main_content_parts.append(report_content)
                main_content_parts.append("")

            # 添加分割说明
            main_content_parts.append("---")
            main_content_parts.append("")
            main_content_parts.append(f"> **注：后续报告已分割到 `{new_doc_name}`**")
            main_content_parts.append(f"> - 分割时间: {datetime.now().isoformat()}")
            main_content_parts.append(f"> - 报告 #{self._extract_report_number(reports[mid_point].group(1))} 及后续报告在新文件中")
            main_content_parts.append("")

            # 写入更新后的主文档
            self.main_doc.write_text("\n".join(main_content_parts), encoding='utf-8')

            # 更新索引
            self._update_index_after_split(new_doc_path, reports, mid_point)

            print(f"文档分割完成:")
            print(f"  - 主文档: {self.main_doc.name} ({self.main_doc.stat().st_size/1024:.1f}KB)")
            print(f"  - 新文档: {new_doc_name} ({new_doc_path.stat().st_size/1024:.1f}KB)")
            print(f"  - 报告分割点: 报告 #{self._extract_report_number(reports[mid_point-1].group(1))} → 报告 #{self._extract_report_number(reports[mid_point].group(1))}")

            return new_doc_path

        except Exception as e:
            print(f"文档分割失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _extract_report_number(self, report_content: str) -> int:
        """从报告内容提取报告编号"""
        match = re.search(r'报告\s*#(\d+)', report_content)
        if match:
            return int(match.group(1))
        return 0

    def _get_document_files(self) -> List[Path]:
        """获取所有分析文档文件"""
        files = []

        # 主文档
        if self.main_doc.exists():
            files.append(self.main_doc)

        # 查找分割文档
        for file in self.release_log_dir.glob("log-analysis-*.md"):
            if file != self.main_doc:
                files.append(file)

        # 按名称排序
        files.sort(key=lambda x: x.name)
        return files

    def _update_index_after_split(self, new_doc_path: Path, reports: List[re.Match], split_point: int):
        """分割后更新索引"""
        index = self.load_index()

        # 更新主文档信息
        main_doc_info = None
        for doc in index.get("documents", []):
            if doc.get("file") == self.main_doc.name:
                main_doc_info = doc
                break

        if main_doc_info:
            # 更新报告范围
            first_report_num = self._extract_report_number(reports[0].group(1))
            last_report_num = self._extract_report_number(reports[split_point-1].group(1))
            main_doc_info["report_range"] = f"{first_report_num}-{last_report_num}"
            main_doc_info["size"] = self.main_doc.stat().st_size
            main_doc_info["is_active"] = False  # 主文档不再活跃（新报告添加到新文档）

        # 添加新文档信息
        new_doc_info = {
            "file": new_doc_path.name,
            "title": f"分析文档 Part {len(index.get('documents', []))}",
            "size": new_doc_path.stat().st_size,
            "report_range": f"{self._extract_report_number(reports[split_point].group(1))}-?",
            "created_at": datetime.now().isoformat(),
            "is_active": True
        }

        index["documents"].append(new_doc_info)

        # 重新解析所有报告
        all_reports = []
        for doc_file in self._get_document_files():
            doc_reports = self._parse_reports_from_file(doc_file)
            all_reports.extend(doc_reports)

        # 按报告编号排序
        all_reports.sort(key=lambda x: x.get("number", 0))
        index["reports"] = all_reports

        self._save_index(index)

    def get_active_document(self) -> Path:
        """
        获取当前活跃文档（用于追加新报告）

        Returns:
            活跃文档路径
        """
        index = self.load_index()

        # 查找活跃文档
        for doc_info in index.get("documents", []):
            if doc_info.get("is_active", False):
                doc_path = self.release_log_dir / doc_info["file"]
                if doc_path.exists():
                    # 检查大小
                    need_split, size = self.check_file_size(doc_path)
                    if need_split:
                        print(f"活跃文档 {doc_info['file']} 大小 {size/1024:.1f}KB 超过限制，需要分割")
                        new_doc = self.split_document()
                        if new_doc:
                            return new_doc
                    return doc_path

        # 默认返回主文档
        return self.main_doc

    def append_report(self, report_content: str, report_num: int = None) -> bool:
        """
        追加新报告

        Args:
            report_content: 报告内容
            report_num: 报告编号，None时自动生成

        Returns:
            是否成功
        """
        try:
            # 获取报告编号
            if report_num is None:
                report_num = self.get_next_report_number()

            # 获取活跃文档
            active_doc = self.get_active_document()

            # 读取文档内容
            content = active_doc.read_text(encoding='utf-8') if active_doc.exists() else ""

            # 查找报告部分
            report_section_pattern = r'(##\s*[七八]、?历次 Log 分析报告.*?)(?=##\s*[八九]、|\Z)'
            report_section_match = re.search(report_section_pattern, content, re.DOTALL)

            if report_section_match:
                # 已有报告部分
                report_section = report_section_match.group(1)

                # 在报告部分末尾追加新报告
                new_report_section = report_section.rstrip()
                if not new_report_section.endswith("---"):
                    new_report_section += "\n\n---\n\n"

                new_report_section += f"### 报告 #{report_num}（{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}）\n\n"
                new_report_section += report_content
                new_report_section += "\n\n---\n\n"

                # 替换报告部分
                new_content = content[:report_section_match.start(1)] + new_report_section + content[report_section_match.end(1):]

            else:
                # 没有报告部分，创建新的
                new_content = content.rstrip()
                if new_content:
                    new_content += "\n\n"

                new_content += "## 七、历次 Log 分析报告\n\n"
                new_content += "---\n\n"
                new_content += f"### 报告 #{report_num}（{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}）\n\n"
                new_content += report_content
                new_content += "\n\n---\n\n"

            # 写入文档
            active_doc.write_text(new_content, encoding='utf-8')

            # 更新索引
            self._update_index_after_append(active_doc, report_num, report_content)

            print(f"报告 #{report_num} 已追加到 {active_doc.name}")
            return True

        except Exception as e:
            print(f"追加报告失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _update_index_after_append(self, doc_path: Path, report_num: int, report_content: str):
        """追加报告后更新索引"""
        index = self.load_index()

        # 更新文档大小
        for doc_info in index.get("documents", []):
            if doc_info["file"] == doc_path.name:
                doc_info["size"] = doc_path.stat().st_size

                # 更新报告范围
                current_range = doc_info.get("report_range", "1-?")
                if current_range.endswith("?"):
                    doc_info["report_range"] = current_range.replace("?", str(report_num))
                else:
                    # 解析范围
                    range_parts = current_range.split("-")
                    if len(range_parts) == 2:
                        try:
                            start = int(range_parts[0])
                            end = int(range_parts[1]) if range_parts[1] != "?" else report_num
                            if report_num > end:
                                doc_info["report_range"] = f"{start}-{report_num}"
                        except ValueError:
                            pass

        # 添加新报告信息
        report_info = {
            "number": report_num,
            "title": f"报告 #{report_num}",
            "file": doc_path.name,
            "content_preview": report_content[:500] + "..." if len(report_content) > 500 else report_content,
            "size": len(report_content),
            "hash": hashlib.md5(report_content.encode()).hexdigest()[:16],
            "timestamp": datetime.now().isoformat()
        }

        index["reports"].append(report_info)

        # 按报告编号排序
        index["reports"].sort(key=lambda x: x.get("number", 0))

        self._save_index(index)

    def generate_report_from_analysis(self, analysis: Dict[str, Any], log_file: str = None) -> str:
        """
        从分析结果生成标准格式报告

        Args:
            analysis: log_analyzer.py的分析结果
            log_file: log文件路径

        Returns:
            标准格式报告内容
        """
        report_lines = []

        # 报告标题已由append_report添加

        # 基本环境信息
        if log_file:
            report_lines.append(f"**本次分析的 log**: `{log_file}`")

        report_lines.append(f"**分析时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"**Claude实例**: WSL (优化循环 #{analysis.get('cycle_count', 1)})")
        report_lines.append("")

        # 错误统计
        report_lines.append("#### 错误统计")
        report_lines.append("")

        errors_found = analysis.get("errors_found", [])
        warnings_found = analysis.get("warnings_found", [])
        patterns_detected = analysis.get("patterns_detected", [])

        report_lines.append(f"- **发现错误**: {len(errors_found)} 个")
        report_lines.append(f"- **发现警告**: {len(warnings_found)} 个")
        report_lines.append(f"- **检测模式**: {', '.join(patterns_detected) if patterns_detected else '无'}")
        report_lines.append(f"- **优先级**: {analysis.get('priority', 'medium')}")
        report_lines.append("")

        # 根本原因分析
        report_lines.append("#### 根本原因分析")
        report_lines.append("")
        report_lines.append(analysis.get("root_cause_analysis", "未发现明显错误"))
        report_lines.append("")

        # 推荐解决方案
        solutions = analysis.get("recommended_solutions", [])
        if solutions:
            report_lines.append("#### 推荐解决方案")
            report_lines.append("")

            for i, solution in enumerate(solutions, 1):
                report_lines.append(f"**方案{i}: {solution.get('description', '无描述')}**")
                report_lines.append(f"类型: {solution.get('type', 'unknown')}")

                if "pattern" in solution:
                    report_lines.append(f"模式: {solution['pattern']}")

                report_lines.append("**实施步骤:**")
                for j, action in enumerate(solution.get("actions", []), 1):
                    report_lines.append(f"{j}. {action}")
                report_lines.append("")

        # 详细错误信息（前5个）
        if errors_found:
            report_lines.append("#### 详细错误信息（前5个）")
            report_lines.append("")

            for i, error in enumerate(errors_found[:5], 1):
                report_lines.append(f"**错误{i} (行 {error.get('line_number', '?')}):**")
                report_lines.append(f"内容: {error.get('content', '')}")
                report_lines.append("")

        # 与历史对比（如果有历史数据）
        index = self.load_index()
        if index.get("reports"):
            last_report = index["reports"][-1]
            report_lines.append("#### 与上一报告对比")
            report_lines.append("")
            report_lines.append(f"- 上一报告: #{last_report.get('number', '?')} ({last_report.get('timestamp', '未知时间')})")
            report_lines.append(f"- 错误数变化: {len(errors_found)} 个 (上一报告: ?)")
            report_lines.append("- 分析: 首次自动化分析，无历史对比数据")
            report_lines.append("")

        # 改动建议
        report_lines.append("#### 改动建议")
        report_lines.append("")
        report_lines.append("基于Claude实例优化循环，建议：")
        report_lines.append("1. 实施上述解决方案中的一项或多项")
        report_lines.append("2. 运行测试验证修复效果")
        report_lines.append("3. 继续下一轮优化循环")
        report_lines.append("")

        # 备注
        report_lines.append("> **备注**: 本报告由Claude实例优化循环自动生成")
        report_lines.append("> - 生成工具: `analysis_document_manager.py`")
        report_lines.append("> - 分析引擎: `log_analyzer.py`")
        report_lines.append("> - 循环管理: `optimization_loop.py`")

        return "\n".join(report_lines)

    def get_report_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取报告历史

        Args:
            limit: 返回的报告数量限制

        Returns:
            报告历史列表
        """
        index = self.load_index()
        reports = index.get("reports", [])

        # 按编号降序排序
        reports.sort(key=lambda x: x.get("number", 0), reverse=True)

        return reports[:limit]

    def find_report_by_number(self, report_num: int) -> Optional[Dict[str, Any]]:
        """
        按编号查找报告

        Args:
            report_num: 报告编号

        Returns:
            报告信息，None表示未找到
        """
        index = self.load_index()

        for report in index.get("reports", []):
            if report.get("number") == report_num:
                return report

        return None

    def cleanup_old_files(self, max_total_size: int = 10 * 1024 * 1024) -> List[str]:
        """
        清理旧文件（保留索引）

        Args:
            max_total_size: 最大总大小（字节）

        Returns:
            被清理的文件列表
        """
        # 实现文件清理逻辑
        # TODO: 根据需求实现
        return []

def test_manager():
    """测试管理器"""
    manager = AnalysisDocumentManager()

    print("=== 分析文档管理器测试 ===")
    print()

    # 1. 检查索引
    index = manager.load_index()
    print(f"1. 索引加载: {len(index.get('documents', []))} 个文档，{len(index.get('reports', []))} 个报告")

    # 2. 检查文件大小
    need_split, size = manager.check_file_size()
    print(f"2. 文件大小检查: {size/1024:.1f}KB, 需要分割: {need_split}")

    # 3. 获取下一个报告编号
    next_num = manager.get_next_report_number()
    print(f"3. 下一个报告编号: #{next_num}")

    # 4. 获取活跃文档
    active_doc = manager.get_active_document()
    print(f"4. 活跃文档: {active_doc.name}")

    # 5. 测试报告生成
    test_analysis = {
        "success": True,
        "errors_found": [
            {"line_number": 10, "content": "测试错误1"},
            {"line_number": 20, "content": "测试错误2"}
        ],
        "warnings_found": [{"line_number": 30, "content": "测试警告"}],
        "patterns_detected": ["connection_error", "resource_error"],
        "root_cause_analysis": "测试根本原因分析",
        "recommended_solutions": [
            {
                "type": "network_fix",
                "description": "修复网络连接",
                "actions": ["检查网络", "调整超时"]
            }
        ],
        "priority": "high",
        "cycle_count": 1
    }

    test_report = manager.generate_report_from_analysis(test_analysis, "test.log")
    print(f"5. 测试报告生成: {len(test_report)} 字符")

    # 6. 测试追加（可选）- 在非交互环境下跳过
    print("6. 跳过交互式测试（非交互环境）")
    print("   测试报告格式生成成功")

    print()
    print("=== 测试完成 ===")

if __name__ == "__main__":
    test_manager()