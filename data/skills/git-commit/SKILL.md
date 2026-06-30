---
name: git-commit
description: "创建规范的 git commit 信息"
---
# Git Commit

## 何时使用
用户要提交代码、commit、生成 commit message 时

## 步骤
1. 先用 `git diff --staged` 或 `git status` 查看改动
2. 根据改动生成遵循 conventional commits 规范的信息
3. 执行 `git commit -m "..."`

## 规范
- 格式: `type(scope): description`
- 类型: feat, fix, refactor, docs, chore, test
- 描述用中文

## 注意事项
- 提交前确认用户同意 commit message
- 不要提交敏感信息
