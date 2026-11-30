@echo off
chcp 65001 >nul
echo.
echo  Coleta dos lotes da Caixa - Palhoca, Sao Jose e Florianopolis
echo  ============================================================
echo.
python coletar.py
if errorlevel 1 (
  echo.
  echo  A coleta nao foi concluida. Veja as mensagens acima.
)
echo.
echo  Pressione qualquer tecla para fechar.
pause >nul
