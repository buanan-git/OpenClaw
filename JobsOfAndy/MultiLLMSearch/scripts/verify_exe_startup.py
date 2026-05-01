#!/usr/bin/env python3
# 验证EXE启动和基础测试流程

import sys
import os
import time
import json
import urllib.request
import urllib.error
import subprocess
from pathlib import Path

def terminate_process(process_name):
    """终止指定进程（Windows）"""
    exe_name = f"{process_name}.exe"
    try:
        # 检查进程是否存在
        check_cmd = f'tasklist /FI "IMAGENAME eq {exe_name}" /NH'
        result = subprocess.run(check_cmd, shell=True, capture_output=True, text=True)

        if exe_name.lower() not in result.stdout.lower():
            print(f"  {exe_name} 未运行")
            return True

        # 终止进程
        print(f"  正在终止 {exe_name}...")
        kill_cmd = f'taskkill /F /IM "{exe_name}" /T'
        result = subprocess.run(kill_cmd, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            print(f"  {exe_name} 已终止")
            return True
        else:
            print(f"  终止失败: {result.stderr}")
            return False
    except Exception as e:
        print(f"  终止进程异常: {e}")
        return False

def check_http_service(port=8082, timeout=60):
    """检查HTTP服务是否可用，尝试多个端点"""
    endpoints = [
        ("/", "根路径"),
        ("/api/health", "健康检查"),
        ("/api/search", "搜索API"),
        ("/api/result", "结果API")
    ]

    start_time = time.time()
    last_error = None

    print(f"  检查HTTP服务 (端口: {port})...")

    while time.time() - start_time < timeout:
        for endpoint, description in endpoints:
            url = f"http://localhost:{port}{endpoint}"
            try:
                req = urllib.request.Request(url, method='GET')
                # 对于搜索和结果API，使用HEAD方法避免触发实际搜索
                if endpoint in ["/api/search", "/api/result"]:
                    req.method = 'HEAD'

                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status in [200, 404, 405]:  # 404/405表示服务器存在但端点不存在
                        print(f"  ✓ 服务响应: {description} (状态: {resp.status})")
                        return True
                    else:
                        print(f"  ? 服务响应: {description} (状态: {resp.status})")
            except urllib.error.HTTPError as e:
                # HTTP错误表示服务器存在
                print(f"  ✓ 服务存在: {description} (HTTP错误: {e.code})")
                return True
            except Exception as e:
                last_error = str(e)
                # 继续尝试其他端点
                pass

        # 所有端点都失败，等待后重试
        if time.time() - start_time < timeout:
            time.sleep(2)
            # 每10秒打印一次进度
            if int(time.time() - start_time) % 10 == 0:
                elapsed = int(time.time() - start_time)
                print(f"  等待服务启动... ({elapsed}/{timeout}秒)")

    print(f"  HTTP服务检查超时 ({timeout}秒)")
    if last_error:
        print(f"  最后错误: {last_error}")
    return False

def main():
    print("=" * 60)
    print("EXE启动和基础测试流程验证")
    print("=" * 60)

    # 设置路径
    project_root = Path(r'D:\OpenClaw\JobsOfAndy\MultiLLMSearch')
    exe_path = project_root / "release" / "MultiLLMSearch_v1.0.0_windows" / "MultiLLMSearch.exe"

    print(f"EXE路径: {exe_path}")
    print(f"项目根目录: {project_root}")

    # 检查EXE文件是否存在
    if not exe_path.exists():
        print(f"错误: EXE文件不存在: {exe_path}")
        return False

    # 终止可能存在的现有进程
    print("\n1. 终止可能存在的现有EXE进程...")
    terminate_process("MultiLLMSearch")

    # 启动EXE
    print("\n2. 启动EXE...")
    try:
        process = subprocess.Popen(
            [str(exe_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8', errors='ignore'
        )
        print(f"  EXE进程已启动 (PID: {process.pid})")

        # 等待启动
        time.sleep(5)

        # 检查进程是否运行
        if process.poll() is not None:
            stdout, stderr = process.communicate()
            print(f"  EXE进程已退出")
            print(f"  标准输出: {stdout[:200] if stdout else '空'}")
            print(f"  错误输出: {stderr[:200] if stderr else '空'}")
            return False

        print("  EXE进程运行正常")

    except Exception as e:
        print(f"  启动EXE失败: {e}")
        return False

    try:
        # 等待HTTP服务就绪
        print("\n3. 等待HTTP服务启动...")
        if not check_http_service():
            print("HTTP服务启动失败")
            return False

        # 测试基础API功能
        print("\n4. 测试基础API功能...")
        try:
            # 发送健康检查请求
            url = "http://localhost:8082/api/health"
            req = urllib.request.Request(url, method='GET')
            with urllib.request.urlopen(req, timeout=10) as resp:
                health_data = json.loads(resp.read().decode('utf-8'))
                print(f"  健康检查响应: {health_data}")

            # 发送简单的搜索请求测试
            test_data = {
                "prompt": "测试EXE启动和基础功能",
                "platforms": ["DS"],  # 只测试DeepSeek平台
                "agg_platform": "DS"
            }
            url = "http://localhost:8082/api/search"
            req = urllib.request.Request(
                url,
                data=json.dumps(test_data).encode('utf-8'),
                method='POST',
                headers={'Content-Type': 'application/json; charset=utf-8'}
            )

            with urllib.request.urlopen(req, timeout=30) as resp:
                search_result = json.loads(resp.read().decode('utf-8'))
                print(f"  搜索请求响应: {search_result}")

                if "search_id" in search_result:
                    print("  ✓ 基础搜索功能正常")
                    return True
                else:
                    print(f"  ✗ 搜索请求失败: {search_result}")
                    return False

        except Exception as e:
            print(f"  API测试失败: {type(e).__name__}: {e}")
            return False

    finally:
        # 停止EXE
        print("\n5. 停止EXE进程...")
        if 'process' in locals() and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
                print("  EXE进程已终止")
            except subprocess.TimeoutExpired:
                process.kill()
                print("  EXE进程已强制终止")

    return True

if __name__ == "__main__":
    success = main()
    if success:
        print("\n" + "=" * 60)
        print("EXE启动和基础测试流程验证成功!")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("EXE启动和基础测试流程验证失败!")
        print("=" * 60)
        sys.exit(1)