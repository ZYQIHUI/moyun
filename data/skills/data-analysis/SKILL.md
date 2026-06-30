---
name: data-analysis
description: "数据分析与可视化。适用于 Excel/CSV 数据分析、统计建模、数学建模 C 题、数据可视化、预测分析等场景。"
version: 1.0.0
---

# 数据分析与可视化

## 何时使用

用户要求分析数据、处理 Excel/CSV、生成图表、统计建模、数学建模 C 题分析时触发。
关键词：数据分析、Excel、CSV、统计、建模、C题、可视化、图表、预测、回归、分类、聚类。

## 输入

- 数据文件（Excel/CSV/TXT）路径
- 分析目标或问题描述
- 可选：题目 PDF（数学建模 C 题）、评价指标、输出格式要求

## 工作流程

### 第一步：数据探索
1. 使用 Read 工具读取数据文件，了解数据规模
2. 编写 Python 脚本进行初步探索：
   ```python
   import pandas as pd
   
   df = pd.read_csv('data.csv')  # 或 pd.read_excel('data.xlsx')
   print(f"数据规模: {df.shape[0]} 行 × {df.shape[1]} 列")
   print(f"\n字段列表: {list(df.columns)}")
   print(f"\n数据类型:\n{df.dtypes}")
   print(f"\n缺失值统计:\n{df.isnull().sum()}")
   print(f"\n基本统计:\n{df.describe()}")
   ```
3. 识别字段类型：数值型、分类型、时间型、文本型
4. 统计缺失值比例和分布

### 第二步：数据清洗
1. 处理缺失值：删除/填充/插值
2. 处理异常值：IQR 法或 Z-score 法
3. 数据类型转换：字符串→日期、编码转换
4. 特征工程（如需要）：归一化、编码、衍生特征

### 第三步：统计分析与可视化
1. 描述性统计：均值、中位数、标准差、分位数
2. 相关性分析：相关系数矩阵、热力图
3. 分布分析：直方图、箱线图、KDE 图
4. 使用 matplotlib/seaborn 生成图表：
   ```python
   import matplotlib.pyplot as plt
   import seaborn as sns
   
   plt.rcParams['font.sans-serif'] = ['SimHei']
   plt.rcParams['axes.unicode_minus'] = False
   
   fig, axes = plt.subplots(2, 2, figsize=(12, 10))
   # 图表内容...
   plt.tight_layout()
   plt.savefig('figures/analysis.png', dpi=150, bbox_inches='tight')
   ```
5. 所有图表保存到 `figures/` 目录

### 第四步：建模（如需要）
1. 根据问题选择合适的模型：
   - 预测问题：线性回归、随机森林、XGBoost
   - 分类问题：逻辑回归、SVM、决策树
   - 聚类问题：K-Means、DBSCAN、层次聚类
   - 时间序列：ARIMA、Prophet
   - 优化问题：线性规划、遗传算法
2. 划分训练集/测试集
3. 训练模型并评估：
   ```python
   from sklearn.model_selection import train_test_split
   from sklearn.metrics import mean_squared_error, r2_score
   
   X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
   model.fit(X_train, y_train)
   y_pred = model.predict(X_test)
   print(f"MSE: {mean_squared_error(y_test, y_pred):.4f}")
   print(f"R²: {r2_score(y_test, y_pred):.4f}")
   ```

### 第五步：生成分析报告
1. 将分析过程和结果写成 Markdown 报告
2. 报告结构：
   - 数据概述（规模、字段、缺失值）
   - 数据清洗过程
   - 描述性统计结果（含表格）
   - 可视化图表（嵌入图片）
   - 建模过程和结果
   - 结论和建议
3. 图表使用 `![图名](figures/xxx.png)` 引用

### 第六步：数学建模 C 题专用流程（如适用）
1. **题面解析**：提取问题背景、问题列表、约束条件、评价指标
2. **数据理解**：字段含义、数据质量、时间范围
3. **问题拆解**：将大问题拆为可独立求解的子问题
4. **逐问求解**：每个子问题独立建模、求解、验证
5. **结果汇总**：所有子问题的答案整合到论文中
6. **可复现性检查**：确保所有代码可以从头运行并得到相同结果

## 允许的工具

- **Read**：读取数据文件、题目 PDF
- **Write**：创建 Python 分析脚本、报告文件
- **Bash**：运行 Python 脚本、安装依赖包
- **Glob**：查找数据文件和图片
- **ListDir**：查看项目结构
- **Grep**：搜索数据中的特定模式

## 注意事项

- 数据分析前必须安装：`pandas`, `matplotlib`, `seaborn`
- 建模额外安装：`scikit-learn`, `scipy`
- 中文字体：`plt.rcParams['font.sans-serif'] = ['SimHei']`
- 所有图表保存到 `figures/` 目录，命名规范：`fig_01_xxx.png`
- 数值结果保留 4 位小数
- 大数据集（>100MB）先采样再分析
- Excel 多 sheet 数据需要逐 sheet 检查

## 输出

- 分析脚本：`analysis.py`（可重复运行）
- 图表文件：`figures/fig_01_xxx.png`
- 分析报告：`analysis_report.md`
- 数据摘要：`data_summary.md`（字段说明、统计信息）

## 失败处理

- **依赖缺失**：运行 `pip install pandas matplotlib seaborn scikit-learn scipy openpyxl`
- **内存不足**：分块读取数据 `pd.read_csv(file, chunksize=10000)`
- **编码错误**：尝试 `encoding='utf-8'`、`'gbk'`、`'gb2312'`
- **图表中文乱码**：安装 SimHei 字体或使用 `plt.rcParams['font.sans-serif'] = ['Microsoft YaHei']`
- **模型不收敛**：增加迭代次数、调整学习率、尝试不同模型
