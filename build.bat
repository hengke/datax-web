@echo off
setlocal
set "ROOT=%~dp0"
set "STATIC=%ROOT%datax-admin\src\main\resources\static"

echo [1/4] Build frontend in web...
pushd "%ROOT%web" || exit /b 1
call npm ci || call npm install || (popd && exit /b 1)
call npm run build:prod || (popd && exit /b 1)
if not exist "dist\index.html" (popd && exit /b 1)
popd

echo [2/4] Clean and recreate static...
if exist "%STATIC%" rmdir /s /q "%STATIC%" || exit /b 1
mkdir "%STATIC%" || exit /b 1

echo [3/4] Copy web\dist into static...
xcopy /e /i /y /q "%ROOT%web\dist\*" "%STATIC%\" || exit /b 1

echo [4/4] Maven package admin (skip tests)...
echo Note: stop any running admin process before packaging.
pushd "%ROOT%" || exit /b 1
call mvn -B -pl datax-admin -am package -DskipTests || (popd && exit /b 1)
popd

echo BUILD SUCCESS
endlocal
exit /b 0
