@echo off
setlocal
set "ROOT=%~dp0"
echo ============================================================
echo Dev mode: run these three commands in three separate shells
echo (frontend dev server on 8082 proxies /api to admin 28456).
echo ============================================================
echo.
echo [Terminal 1 - admin, port 28456]
echo   cd /d "%ROOT%"
echo   mvn -pl datax-admin -am spring-boot:run -Dspring-boot.run.arguments=--server.port=28456
echo.
echo [Terminal 2 - executor, port 28081]
echo   cd /d "%ROOT%"
echo   mvn -pl datax-executor -am spring-boot:run -Dspring-boot.run.arguments=--server.port=28081
echo.
echo [Terminal 3 - frontend dev server, port 8082]
echo   cd /d "%ROOT%web"
echo   npm install
echo   npm run dev
echo.
echo Note: for release builds, run build.bat instead.
endlocal
exit /b 0
