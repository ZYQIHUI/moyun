---
name: latex-paper
description: "生成 LaTeX 论文或报告。适用于数学建模论文、学术报告、课程论文、实验报告等需要 LaTeX 排版的场景。"
version: 1.0.0
---

# LaTeX 论文/报告生成

## 何时使用

用户要求生成论文、LaTeX 文档、学术报告、数学建模论文、课程论文、实验报告（LaTeX 格式）时触发。
关键词：论文、LaTeX、tex、建模论文、学术报告、thesis、paper、report。

## 输入

- 题目或主题描述
- 可选：题目 PDF、参考数据、附件材料
- 可选：模板要求、页数要求、提交格式

## 工作流程

### 第一步：分析需求
1. 从用户描述中提取：标题、作者、文档类型（论文/报告/实验报告）
2. 确定章节结构：摘要、问题分析、方法、实验/结果、结论、参考文献
3. 如果是数学建模 C 题，额外提取：问题列表、数据字段、建模目标、评价指标

### 第二步：生成文档骨架
1. 使用 Write 工具创建 `.tex` 文件
2. 包含完整的 LaTeX  preamble：
   ```latex
   \documentclass[12pt,a4paper]{article}
   \usepackage[UTF8]{ctex}
   \usepackage{amsmath,amssymb,graphicx,float,booktabs}
   \usepackage{geometry}
   \geometry{left=2.5cm,right=2.5cm,top=2.5cm,bottom=2.5cm}
   \usepackage{hyperref}
   \usepackage{listings}
   \usepackage{xcolor}
   ```
3. 搭建所有章节的 section/subsection 框架

### 第三步：逐章节填充内容
1. 按章节顺序填充：摘要 → 问题重述 → 问题分析 → 模型假设 → 模型建立 → 模型求解 → 结果分析 → 结论
2. 数学公式使用 LaTeX 公式环境
3. 图表使用 `\begin{figure}` 和 `\begin{table}` 环境
4. 代码使用 `\begin{lstlisting}` 环境
5. 引用使用 `\cite{}` 和 `\ref{}`

### 第四步：编译验证
1. 使用 Bash 工具运行 LaTeX 编译命令：
   ```
   xelatex main.tex && xelatex main.tex
   ```
   （运行两次以解析交叉引用）
2. 检查编译日志中的错误和警告
3. 如果有编译错误，修复 .tex 文件后重新编译

### 第五步：质量检查
1. 检查所有章节是否有内容（非空）
2. 检查图表编号是否连续
3. 检查交叉引用是否正确
4. 检查参考文献格式是否统一

## 允许的工具

- **Write**：创建和写入 .tex 文件
- **Read**：读取参考材料和已有内容
- **Bash**：运行 xelatex/pdflatex 编译、bibtex
- **Glob**：查找已有的图片、数据文件
- **Grep**：搜索引用和标签

## 注意事项

- 中文论文必须使用 `ctex` 宏包和 `xelatex` 编译
- 数学公式不要使用已废弃的 `$$...$$`，改用 `\[...\]`
- 图表文件路径使用相对路径
- 如果用户没有提供具体数据，使用合理的占位内容并标注 `[待补充]`
- 编译失败时优先检查：未闭合的环境、未转义的特殊字符（`%`、`&`、`_`）

## 输出

- 主要文件：`main.tex`（或用户指定的文件名）
- 辅助文件：图片放在 `figures/` 目录，数据放在 `data/` 目录
- 编译产物：`main.pdf`

## 失败处理

- **编译失败**：读取 `.log` 文件定位错误行号，修复后重新编译，最多重试 3 次
- **缺少宏包**：提示用户安装对应 TeX Live 宏包
- **图片缺失**：生成占位图说明或使用 `\fbox` 替代
- **交叉引用未解析**：运行两次编译
