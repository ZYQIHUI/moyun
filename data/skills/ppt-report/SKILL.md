---
name: ppt-report
description: "生成 PPT 汇报或演示文稿。适用于课堂汇报、项目答辩、技术分享、实验总结等需要 .pptx 格式的场景。"
version: 1.0.0
---

# PPT 汇报生成

## 何时使用

用户要求生成 PPT、演示文稿、课堂汇报、项目答辩、技术分享 slides 时触发。
关键词：PPT、演示、汇报、答辩、presentation、slides、幻灯片、pptx。

## 输入

- 汇报主题或内容描述
- 可选：论文/报告文档（从中提取内容）
- 可选：页数要求、风格偏好

## 工作流程

### 第一步：分析需求
1. 确定汇报类型：课堂汇报 / 项目答辩 / 技术分享 / 实验总结
2. 从用户描述或提供的文档中提取核心内容
3. 规划页数（一般 10-20 页）和章节结构

### 第二步：生成提纲
1. 确定 slide 结构：
   - 封面页：标题、作者、日期
   - 目录页：章节概览
   - 内容页：每章 2-4 页
   - 总结页：要点回顾
   - 致谢页

### 第三步：生成 Python 脚本
1. 使用 Write 工具创建 `generate_ppt.py`
2. 脚本使用 `python-pptx` 库：
   ```python
   from pptx import Presentation
   from pptx.util import Inches, Pt, Emu
   from pptx.dml.color import RGBColor
   from pptx.enum.text import PP_ALIGN
   
   prs = Presentation()
   prs.slide_width = Inches(13.333)
   prs.slide_height = Inches(7.5)
   
   # 封面页
   slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank layout
   # 添加标题、副标题...
   
   # 内容页
   for section in sections:
       slide = prs.slides.add_slide(prs.slide_layouts[6])
       # 添加标题文本框
       # 添加内容文本框（要点列表）
   
   prs.save('presentation.pptx')
   ```
3. 设置统一风格：字体、颜色、布局

### 第四步：运行脚本
1. 使用 Bash 工具运行：`python generate_ppt.py`
2. 检查是否成功生成 .pptx 文件
3. 验证文件大小合理

### 第五步：质量检查
1. 检查总页数是否合理
2. 检查每页是否有标题
3. 检查内容是否完整覆盖所有章节

## 允许的工具

- **Write**：创建 Python 生成脚本
- **Read**：读取参考文档、论文内容
- **Bash**：运行 `python generate_ppt.py`、安装 python-pptx
- **Glob**：查找图片和数据文件

## 注意事项

- 先检查 python-pptx 是否已安装，未安装则运行 `pip install python-pptx`
- 使用宽屏比例（13.333 x 7.5 英寸 = 16:9）
- 标题字体：黑体或微软雅黑，32-36pt
- 正文字体：宋体或微软雅黑，18-24pt
- 每页要点不超过 5 条，每条不超过 2 行
- 颜色方案：深色标题 + 浅灰正文 + 蓝色强调
- 适当使用 `PP_ALIGN.CENTER` 和 `PP_ALIGN.LEFT`

## 输出

- 主文件：`presentation.pptx`（或用户指定的文件名）
- 辅助文件：`generate_ppt.py`（可重复生成）

## 失败处理

- **python-pptx 未安装**：运行 `pip install python-pptx`
- **脚本运行错误**：读取错误信息，修复脚本后重试
- **字体缺失**：使用系统默认字体替代
- **内容过多**：精简文字，每页只保留核心要点
