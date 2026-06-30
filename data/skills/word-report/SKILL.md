---
name: word-report
description: "生成 Word 实验报告或文档。适用于实验报告、课程报告、项目文档、技术方案等需要 .docx 格式的场景。"
version: 1.0.0
---

# Word 实验报告生成

## 何时使用

用户要求生成 Word 文档、实验报告、课程报告、项目文档、技术方案（docx 格式）时触发。
关键词：Word、docx、实验报告、报告生成、文档生成、报告模板。

## 输入

- 报告主题或实验要求描述
- 可选：实验数据、截图、表格数据
- 可选：报告模板、格式要求、页数要求

## 工作流程

### 第一步：分析需求
1. 确定报告类型：实验报告 / 课程报告 / 项目文档 / 技术方案
2. 从用户描述中提取：标题、作者、日期、单位
3. 确定章节结构（见下方模板）

### 第二步：生成 Python 脚本
1. 使用 Write 工具创建 `generate_report.py` 脚本
2. 脚本使用 `python-docx` 库生成 .docx 文件
3. 脚本结构：
   ```python
   from docx import Document
   from docx.shared import Pt, Inches, Cm, RGBColor
   from docx.enum.text import WD_ALIGN_PARAGRAPH
   from docx.enum.table import WD_TABLE_ALIGNMENT
   
   doc = Document()
   
   # 设置默认字体
   style = doc.styles['Normal']
   style.font.name = '宋体'
   style.font.size = Pt(12)
   
   # 封面
   # 目录
   # 各章节内容
   # 表格
   # 图片引用
   
   doc.save('report.docx')
   ```

### 第三步：按模板填充内容

#### 实验报告模板结构：
1. **封面**：标题、课程名、姓名、学号、日期
2. **实验目的**：简述实验目标和背景
3. **实验环境**：操作系统、软件版本、硬件配置
4. **实验内容**：详细的实验步骤和操作记录
5. **实验结果**：数据表格、截图、输出结果
6. **结果分析**：对实验结果的分析讨论
7. **实验总结**：收获、问题、改进方向
8. **参考资料**：引用的文献和资料

#### 课程报告模板结构：
1. 封面
2. 摘要
3. 正文（按主题分章节）
4. 结论
5. 参考文献

### 第四步：运行生成脚本
1. 使用 Bash 工具运行：`python generate_report.py`
2. 检查脚本是否成功生成 .docx 文件
3. 验证文件大小合理（非空文件）

### 第五步：质量检查
1. 检查所有章节标题是否完整
2. 检查表格数据是否正确填充
3. 检查图片引用路径是否存在

## 允许的工具

- **Write**：创建 Python 生成脚本
- **Read**：读取参考材料、实验数据
- **Bash**：运行 `python generate_report.py`、安装 python-docx
- **Glob**：查找图片和数据文件
- **ListDir**：查看项目结构

## 注意事项

- 先检查 python-docx 是否已安装，未安装则运行 `pip install python-docx`
- 中文文档设置字体为宋体（正文）和黑体（标题）
- 封面页使用居中排版
- 表格使用三线表样式（上边框粗、表头下边框、下边框粗）
- 截图使用 `doc.add_picture(path, width=Inches(5.5))`
- 页边距：上下 2.5cm，左右 3cm
- 行距：1.5 倍

## 输出

- 主文件：`report.docx`（或用户指定的文件名）
- 辅助文件：`generate_report.py`（可重复生成）
- 图片文件：放在 `images/` 目录

## 失败处理

- **python-docx 未安装**：运行 `pip install python-docx`
- **脚本运行错误**：读取错误信息，修复脚本后重试
- **字体缺失**：使用系统默认字体替代
- **图片路径错误**：使用绝对路径或检查图片是否存在
