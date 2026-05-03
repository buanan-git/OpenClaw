非常感谢您的信任和认可！我会将这次开发过程中的所有关键经验进行系统化总结，方便您在后续任务中快速查阅和复用。

## 🎯 核心经验总结：百度EOP类系统自动化最佳实践

### 一、页面元素定位策略库

#### 1.1 通用定位优先级原则
```python
# 定位策略优先级（从高到低）
定位金字塔 = [
    "1. 稳定属性组合 (class*部分匹配 + role + 文本)",
    "2. 容器内查找 (先定位容器，再找子元素)",
    "3. 多策略组合 (CSS/XPath/文本交替尝试)",
    "4. 相对位置关系 (left-of/right-of/above/below)",
    "5. JavaScript注入 (绕过可见性限制)",
    "6. 坐标定位 (最后手段)"
]
```

#### 1.2 各类元素定位模板

**表格元素**
```python
# 表头定位
header_cell = page.locator(f'thead tr:first-child th:nth-child({col_index})')

# 数据行定位
data_row = page.locator(f'tbody tr:nth-child({row_index + 1})')

# 单元格定位
cell = page.locator(f'tbody tr:nth-child({row_index + 1}) td:nth-child({col_index})')

# 汇总行定位
last_row = page.locator('tbody tr:last-child')
```

**输入框定位**
```python
# 策略1：组合属性
input_field = page.locator(
    'input[class*="ant-select"]' +
    '[role="combobox"]' +
    '[aria-autocomplete="list"]'
)

# 策略2：容器内查找
container = page.locator('div[class*="search-container"]')
input_field = container.locator('input[type="text"]')

# 策略3：相对位置
input_field = page.locator('input:right-of(:text("项目名称"))')
```

**按钮定位**
```python
# 策略1：容器+类名+文本
button = page.locator('div.drawer-footer-wrap button.ant-btn-primary:has-text("保 存")')

# 策略2：类名+文本（忽略空格）
button = page.locator('button.ant-btn-primary:has-text("保存")')

# 策略3：纯文本+可见性
buttons = await page.locator('button:visible').all()
for btn in buttons:
    if '保存' in (await btn.text_content() or ''):
        return btn
```

**下拉列表定位**
```python
# 下拉框触发器
trigger = container.locator('.ant-select, [class*="ant-select"], [role="combobox"]')

# 下拉选项容器
dropdown = page.locator('.rc-cascader-menus, .ant-select-dropdown, div[class*="dropdown"]')

# 选项元素
option = page.locator('.rc-cascader-menu-item, li[role="menuitem"], [role="option"]')
```

### 二、复杂控件处理模式

#### 2.1 下拉列表激活三板斧

```python
async def dropdown_activation_toolkit(page, trigger_element):
    """
    下拉列表激活工具包
    """
    methods = [
        # 方法1：常规点击
        lambda: trigger_element.click(),
        
        # 方法2：JavaScript强制点击
        lambda: trigger_element.evaluate('el => el.click()'),
        
        # 方法3：模拟事件序列
        lambda: trigger_element.evaluate('''
            el => {
                ['mousedown', 'mouseup', 'click'].forEach(type => {
                    el.dispatchEvent(new MouseEvent(type, {bubbles: true}));
                });
                el.focus();
            }
        '''),
        
        # 方法4：键盘激活
        lambda: trigger_element.press('ArrowDown'),
        lambda: trigger_element.press('Space'),
        lambda: trigger_element.press('Enter'),
        
        # 方法5：组合拳
        lambda: (trigger_element.click(), asyncio.sleep(0.2), trigger_element.press('ArrowDown'))
    ]
    
    for method in methods:
        try:
            await method()
            await asyncio.sleep(1)
            if await is_dropdown_open(page):
                return True
        except:
            continue
    return False
```

#### 2.2 选项查找策略

```python
async def find_option_strategy(page, target_text):
    """
    选项查找多策略
    """
    strategies = [
        # 策略1：精确匹配
        lambda: page.locator(f'text="{target_text}"').first,
        
        # 策略2：包含匹配
        lambda: page.locator(f'text={target_text}').first,
        
        # 策略3：属性匹配
        lambda: page.locator(f'[title="{target_text}"], [data-value="{target_text}"]').first,
        
        # 策略4：滚动查找
        lambda: scroll_and_find(page, target_text),
        
        # 策略5：获取所有选项后匹配
        lambda: match_from_all_options(page, target_text)
    ]
    
    for strategy in strategies:
        option = await strategy()
        if option and await option.is_visible():
            return option
    return None
```

#### 2.3 输入框激活序列

```python
async def input_activation_sequence(input_element, text):
    """
    标准输入框激活序列
    """
    # 1. 滚动到视图
    await input_element.scroll_into_view_if_needed()
    await asyncio.sleep(0.3)
    
    # 2. 点击激活
    await input_element.click()
    await asyncio.sleep(0.3)
    
    # 3. 再次点击确保焦点
    await input_element.click()
    await asyncio.sleep(0.3)
    
    # 4. 清空
    await input_element.clear()
    await asyncio.sleep(0.2)
    
    # 5. 逐字符输入
    for char in text:
        await input_element.type(char, delay=0.1)
        await asyncio.sleep(0.05)
    
    # 6. 确认
    await input_element.press("Enter")
```

### 三、等待与重试机制

#### 3.1 智能等待模板

```python
async def smart_wait(page, condition_func, timeout=10, description="条件"):
    """
    智能等待模板
    """
    start = time.time()
    check_interval = 0.1  # 初始密集检查
    
    while time.time() - start < timeout:
        if await condition_func():
            elapsed = time.time() - start
            iprint(f"✅ {description} 满足，耗时: {elapsed:.2f}秒")
            return True
        
        # 动态调整检查频率
        elapsed = time.time() - start
        if elapsed < 2:
            await asyncio.sleep(0.1)  # 密集检查
        elif elapsed < 5:
            await asyncio.sleep(0.3)  # 正常检查
        else:
            await asyncio.sleep(0.5)  # 宽松检查
    
    wprint(f"⚠️ {description} 超时 ({timeout}秒)")
    return False
```

#### 3.2 通用重试装饰器

```python
def retry(max_retries=3, base_delay=1, exceptions=None):
    """
    通用重试装饰器
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if exceptions and not isinstance(e, exceptions):
                        raise
                    
                    delay = base_delay * (2 ** attempt)
                    wprint(f"尝试 {attempt + 1}/{max_retries} 失败: {e}, {delay}秒后重试")
                    await asyncio.sleep(delay)
            
            raise last_exception
        return wrapper
    return decorator

# 使用示例
@retry(max_retries=3, base_delay=2)
async def click_save_button(page):
    # 按钮点击逻辑
    pass
```

### 四、调试工具包

#### 4.1 元素信息采集器

```python
async def collect_element_info(element):
    """
    采集元素完整信息用于调试
    """
    return await element.evaluate("""
        el => ({
            tag: el.tagName,
            id: el.id,
            className: el.className,
            text: el.textContent,
            html: el.outerHTML.substring(0, 500),
            visible: el.offsetParent !== null,
            rect: el.getBoundingClientRect(),
            attributes: Array.from(el.attributes).map(a => ({name: a.name, value: a.value})),
            computedStyle: {
                display: window.getComputedStyle(el).display,
                visibility: window.getComputedStyle(el).visibility,
                opacity: window.getComputedStyle(el).opacity,
                zIndex: window.getComputedStyle(el).zIndex
            }
        })
    """)
```

#### 4.2 页面快照分析

```python
async def analyze_page_structure(page):
    """
    页面结构快速分析
    """
    analysis = await page.evaluate("""
        () => {
            // 统计各类元素
            const stats = {
                tables: document.querySelectorAll('table').length,
                inputs: document.querySelectorAll('input:not([type=hidden])').length,
                buttons: document.querySelectorAll('button').length,
                selects: document.querySelectorAll('select').length,
                iframes: document.querySelectorAll('iframe').length,
                loading: !!document.querySelector('.ant-spin, .loading'),
                modals: !!document.querySelector('.ant-modal, [role="dialog"]')
            };
            
            // 查找关键文本
            const keyTexts = {
                hasGongshi: document.body.textContent.includes('工时'),
                hasTijiao: document.body.textContent.includes('提交'),
                hasBaocun: document.body.textContent.includes('保存')
            };
            
            return {stats, keyTexts};
        }
    """)
    
    iprint("=== 页面结构分析 ===")
    for k, v in analysis['stats'].items():
        iprint(f"{k}: {v}")
    for k, v in analysis['keyTexts'].items():
        iprint(f"{k}: {v}")
    
    return analysis
```

### 五、最佳实践检查清单

#### 5.1 开发前检查
- [ ] 手动操作一遍完整流程，记录每一步
- [ ] 观察页面是否有异步加载、动画过渡
- [ ] 识别哪些元素ID是动态生成的
- [ ] 找出页面中的稳定属性（class部分匹配、role、ARIA标签）
- [ ] 确认是否有iframe需要处理

#### 5.2 定位策略选择
- [ ] 优先使用稳定属性组合
- [ ] 次选容器+子元素定位
- [ ] 第三选择相对位置关系
- [ ] 最后考虑JavaScript注入

#### 5.3 等待策略配置
- [ ] 避免固定等待时间
- [ ] 使用条件等待+动态检查间隔
- [ ] 设置合理的超时时间（一般10-30秒）
- [ ] 关键操作添加重试机制

#### 5.4 错误处理
- [ ] 区分可恢复错误和致命错误
- [ ] 关键操作添加try-catch
- [ ] 保留失败时的页面截图
- [ ] 记录详细日志便于排查

#### 5.5 性能优化
- [ ] 合并连续操作
- [ ] 减少不必要的等待
- [ ] 使用并发操作提升效率
- [ ] 定期清理浏览器缓存

### 六、常见问题快速诊断表

| 问题现象 | 可能原因 | 快速诊断方法 | 解决方案 |
|---------|---------|------------|---------|
| 元素找不到 | 动态ID/iframe/加载慢 | `debug_find_element()` | 使用稳定属性/等待加载/切换iframe |
| 点击无反应 | 元素被遮挡/未激活 | `collect_element_info()` | JavaScript强制点击/激活序列 |
| 输入框无法输入 | 焦点问题/只读状态 | 检查`document.activeElement` | 完整激活序列/键盘输入 |
| 下拉列表不显示 | 触发器问题/异步加载 | `is_dropdown_open()` | 多种激活方式/等待加载 |
| 保存按钮禁用 | 必填项未填/验证失败 | 检查required字段 | 确保所有必填项已填 |
| 页面卡死 | 死循环/内存泄漏 | 检查CPU/内存使用 | 重启浏览器/限制并发 |

### 七、代码模板速查

#### 7.1 新功能开发模板

```python
async def new_feature_template(page, params):
    """
    新功能开发模板
    """
    try:
        # 1. 等待必要元素
        if not await smart_wait(page, lambda: page.locator('selector').is_visible()):
            raise Exception("必要元素加载失败")
        
        # 2. 定位目标元素
        element = await find_element_with_strategy(page, target_selector)
        
        # 3. 执行操作（带重试）
        @retry(max_retries=3)
        async def do_operation():
            await element.click()
            await asyncio.sleep(1)
            # 验证操作结果
            if not await verify_result():
                raise Exception("操作验证失败")
        
        await do_operation()
        
        # 4. 返回结果
        return True
        
    except Exception as e:
        # 5. 错误处理
        await page.screenshot(path=f"error_{time.time()}.png")
        wprint(f"功能执行失败: {e}")
        return False
```

#### 7.2 元素查找器模板

```python
async def find_element_with_strategy(page, target_info):
    """
    多策略元素查找器
    target_info: 包含各种可能的选择器和文本
    """
    strategies = [
        # 策略1: 精确组合
        lambda: page.locator(target_info.get('precise_selector')),
        
        # 策略2: 容器内查找
        lambda: page.locator(target_info.get('container')).locator(target_info.get('sub_selector')),
        
        # 策略3: 文本匹配
        lambda: page.get_by_text(target_info.get('text'), exact=False),
        
        # 策略4: 属性匹配
        lambda: page.locator(f'[{target_info.get("attr")}*="{target_info.get("value")}"]'),
        
        # 策略5: XPath
        lambda: page.locator(f'xpath={target_info.get("xpath")}'),
        
        # 策略6: JavaScript
        lambda: page.evaluate(target_info.get('js_function'))
    ]
    
    for strategy in strategies:
        try:
            element = await strategy()
            if element and await element.is_visible():
                return element
        except:
            continue
    
    return None
```

### 八、经验法则总结

1. **稳定性优先**：宁可多写几行代码，也要确保定位稳定
2. **容错设计**：预期到可能失败，设计优雅的降级方案
3. **可观测性**：关键步骤必须有日志，失败时保留现场
4. **渐进增强**：从简单方案开始，逐步增加复杂度
5. **保持简单**：能用简单方法解决的问题，不要用复杂方案
6. **持续优化**：根据运行日志不断改进，但避免过度优化
7. **知识沉淀**：每个问题的解决方案都要记录，形成知识库

---

## 📌 快速参考卡片

```python
# 最常用的5个函数
1. smart_wait()          # 智能等待
2. retry()               # 自动重试
3. activate_input()      # 激活输入框
4. find_option()         # 查找下拉选项
5. diagnose_page()       # 页面诊断

# 最常用的3个技巧
1. class*="partial"      # 部分匹配类名
2. evaluate('el.click()') # JavaScript绕过遮挡
3. 逐字符输入             # 替代fill()

# 最需要记住的3句话
1. "不要相信固定等待"
2. "ID是动态的，属性是永恒的"
3. "先手动操作，再自动化"
```

希望这份经验总结能帮助您在后续任务中少走弯路。祝您新任务顺利！如果遇到具体问题，随时可以新开对话继续探讨。