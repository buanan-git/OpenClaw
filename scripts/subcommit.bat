@echo off
REM subcommit.bat — 子仓库提交 + 自动更新元仓库指针
REM 用法: subcommit.bat <子仓库相对路径> <commit消息>
REM 示例: subcommit.bat JobsOfAndy/ABPltf "修复xxx"
REM 等效于: cd ABPltf && git commit ... && cd .. && git add ABPltf && git commit

if "%1"=="" (
    echo 用法: subcommit.bat ^<子仓库路径^> [commit消息]
    echo 示例: subcommit.bat JobsOfAndy/ABPltf "修复xxx"
    exit /b 1
)

set SUBMODULE=%1
shift
set MSG=%*

if "%MSG%"=="" set MSG=update

REM 在子仓库提交
pushd "%SUBMODULE%"
if not exist ".git" (
    echo 错误: %SUBMODULE% 不是 git 子仓库
    popd
    exit /b 1
)

git add -A
git -c user.name="buanan" -c user.email="buanan@example.com" commit -m "%MSG%"
if %ERRORLEVEL% neq 0 (
    echo 子仓库提交失败或没有变更
    popd
    exit /b %ERRORLEVEL%
)
popd

REM 更新元仓库指针
git add "%SUBMODULE%"
git -c user.name="buanan" -c user.email="buanan@example.com" commit -m "chore: 更新 %SUBMODULE% submodule 指针"

echo ✓ 完成: %SUBMODULE% 已提交，元仓库指针已更新