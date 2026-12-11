
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup


# Корневая папка проекта
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Путь к файлу со списком URL
URLS_FILE = PROJECT_ROOT / "urls.txt"

# Папка для сохранения HTML
HTML_DIR = PROJECT_ROOT / "data" / "html"

# Пауза между запросами в секундах
REQUEST_DELAY = 2

# Тайм-аут: подключение 5 секунд, ожидание ответа 20 секунд
REQUEST_TIMEOUT = (5, 20)


def load_urls() -> list[str]:
    """Читает URL из файла и исключает повторы."""

    if not URLS_FILE.exists():
        raise FileNotFoundError(
            f"Файл со списком URL не найден: {URLS_FILE}"
        )

    urls = []

    with URLS_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            url = line.strip()

            if url and not url.startswith("#"):
                urls.append(url)

    # Убираем повторы, сохраняя порядок
    urls = list(dict.fromkeys(urls))

    return urls


def download_page(
    session: requests.Session,
    url: str,
    page_number: int
) -> bool:
    """Загружает HTML-страницу и сохраняет её на диск."""

    filename = f"page_{page_number:03d}.html"
    file_path = HTML_DIR / filename

    try:
        response = session.get(
            url,
            timeout=REQUEST_TIMEOUT
        )

        # Проверяем HTTP-статус
        response.raise_for_status()

    except requests.RequestException as error:
        print(f"Ошибка загрузки: {url}")
        print(f"Причина: {error}")

        return False

    try:
        # Сохраняем исходные байты HTML
        file_path.write_bytes(response.content)

    except OSError as error:
        print(f"Ошибка сохранения {filename}: {error}")
        return False

    # Изучаем HTML, но пока не извлекаем цены
    soup = BeautifulSoup(response.content, "html.parser")

    # Получаем заголовок страницы
    title = (
        soup.title.get_text(" ", strip=True)
        if soup.title
        else "Без заголовка"
    )

    # Считаем количество HTML-таблиц
    tables = soup.find_all("table")

    # Считаем количество строк во всех таблицах
    rows_count = sum(
        len(table.find_all("tr"))
        for table in tables
    )

    print("Загрузка успешна!")
    print(f"URL: {url}")
    print(f"HTTP-статус: {response.status_code}")
    print(f"Заголовок: {title}")
    print(f"Размер HTML: {len(response.content)} байт")
    print(f"Количество таблиц: {len(tables)}")
    print(f"Количество строк таблиц: {rows_count}")
    print(f"Сохранено: {file_path}")

    return True


def main() -> None:
    """Основная функция программы."""

    # Создаём папку для HTML, если её ещё нет
    HTML_DIR.mkdir(parents=True, exist_ok=True)

    # Получаем список URL
    try:
        urls = load_urls()
    except (OSError, UnicodeError) as error:
        print(f"Ошибка чтения списка URL: {error}")
        return

    if not urls:
        print("Список URL пуст.")
        return

    print(f"Найдено URL: {len(urls)}")
    print("Начинаем загрузку...\n")

    successful = 0
    failed = 0

    # Создаём одну HTTP-сессию для всех запросов
    with requests.Session() as session:

        session.headers.update({
            "User-Agent": "PriceArchiveStudentProject/1.0"
        })

        for index, url in enumerate(urls, start=1):

            print(f"\n[{index}/{len(urls)}] Загрузка страницы")

            result = download_page(
                session,
                url,
                index
            )

            if result:
                successful += 1
            else:
                failed += 1

            # Пауза между запросами
            if index < len(urls):
                time.sleep(REQUEST_DELAY)

    print("\n========== РЕЗУЛЬТАТ ==========")
    print(f"Всего URL: {len(urls)}")
    print(f"Успешно загружено: {successful}")
    print(f"Ошибок: {failed}")
    print(f"HTML сохранены в: {HTML_DIR}")


if __name__ == "__main__":
    main()
