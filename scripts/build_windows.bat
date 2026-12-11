@echo off
chcp 65001 >nul
REM Windows 一键打包：前端 dist + PyInstaller 单文件 exe
setlocal
cd /d "%~dp0.."

echo [1/3] 构建前端...
call npm install --prefix frontend || goto :err
call npm run build --prefix frontend || goto :err

echo [2/3] 安装后端依赖与 PyInstaller...
cd backend
pip install -r requirements.txt pyinstaller || goto :err

echo [3/3] PyInstaller 打包...
pyinstaller --clean --noconfirm jiagongdan.spec --distpath ..\output\win --workpath ..\output\build || goto :err
cd ..
echo.
echo 完成: output\win\加工单生成系统.exe
echo 首次运行会在 exe 同级生成 data\(数据库) 与 frontend-dist\(页面)
goto :eof
:err
echo 打包失败，请检查上方错误
exit /b 1
