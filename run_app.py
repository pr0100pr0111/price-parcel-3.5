import sys # чтобы подсунуть streamlit те же аргументы, что мы набрали бы в терминале
from pathlib import Path # для пути к самому приложению
from streamlit.web import cli as streamlit_cli # тот же код, который запускает команда streamlit run

app_path = Path(__file__).parent / "dashboard" / "app.py" # где лежит сам дашборд
sys.argv = [ # собираем то же самое, что набрали бы руками в терминале
    "streamlit", "run", str(app_path), # запускаем дашборд
    "--browser.gatherUsageStats", "false", # не отправляем статистику
    "--server.showEmailPrompt", "false", # и не спрашиваем email при первом запуске
]
sys.exit(streamlit_cli.main()) # поднимаем сервер и ждем, пока его не остановят
