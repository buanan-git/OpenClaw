@echo off
REM setup-hooks.bat — 初始化元仓库 git hooks
REM 运行: setup-hooks.bat

git config core.hooksPath scripts/hooks
echo [setup-hooks] hooksPath 已配置为: scripts/hooks
echo [setup-hooks] 完成！每次 git commit 时会自动暂存 submodule 指针更新