# OpenClaw Backup - 产品需求文档

## 产品概述

CLI 工具，用于备份和恢复 OpenClaw Agent workspaces 到 Git 仓库。

## 目标用户

使用 OpenClaw 多 Agent 架构的开发者，需要：
- 定期备份 workspace 配置
- 跨机器同步 Agent 环境
- 版本化管理 Agent 配置变更

## 核心功能

### PR#1 - 基础 CLI
- [x] `init` - 初始化备份配置
- [x] `list` - 列出可备份 agents
- [x] `push` - 推送备份到远程仓库
- [x] `pull` - 从远程仓库拉取恢复

### PR#2 - 增强功能
- [x] `--dry-run` 预览模式
- [x] pull 冲突保护 + `--force` 强制覆盖
- [x] `.ocbackupignore` 忽略规则（全局+局部）
- [x] 网络错误友好提示
- [x] pytest 单元测试（16 passed）

### 待规划
- [ ] PR#3 - 加密备份
- [ ] PR#4 - 定时自动备份
- [ ] PR#5 - 多仓库支持

## 验收标准

- AC-1: 用户可以一键备份所有 workspaces
- AC-2: 恢复时不会意外覆盖本地修改（除非强制）
- AC-3: 敏感文件可通过 ignore 规则排除
- AC-4: 所有命令都有 `--dry-run` 预览

## 数据埋点建议

- 备份频率统计
- 最常用的 ignore 规则
- 恢复冲突发生率

---
_创建: 2026-03-04 | 最后更新: 2026-03-04_
