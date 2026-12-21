import math
from urllib.parse import urlsplit
import io # нужен, чтобы читать CSV, который пользователь загрузил прямо в браузере
from pathlib import Path # для удобной работы с путями к файлам и папкам на любом компьютере
import pandas as pd # для работы с таблицами (как Excel, только внутри Python)
import streamlit as st # превращает этот Python-файл в веб-сайт с дашбордом

st.set_page_config( # базовые настройки страницы; это должна быть самая первая команда streamlit в файле
    page_title="Кейс 05 (Яндекс): прайс из HTML", # текст, который будет написан на вкладке в браузере
    layout="wide", # растягиваем дашборд на всю ширину экрана, чтобы таблицы не сжимались
)

current_script_path = Path(__file__).resolve() # узнаем полный путь к этому файлу app.py на диске
dashboard_folder_path = current_script_path.parent # поднимаемся на шаг вверх и попадаем в папку dashboard
project_root_folder_path = dashboard_folder_path.parent # поднимаемся еще выше и попадаем в корень всего проекта
data_folder_path = project_root_folder_path / "data" # собираем путь к папке data, куда команда положит CSV

ALLOWED_PRICE_TYPE_NAMES = { # множество всех допустимых типов цены, которые мы утвердили в инструкции разметки
    "exact", # точная фиксированная цена (например, 1000 руб.)
    "from", # цена с приставкой "от" (например, от 2500 руб.)
    "cond_free", # условный ноль (например, 0 руб. при дальнейшем ремонте)
    "free", # безусловно бесплатная услуга (например, выезд курьера бесплатно)
    "range", # диапазон с нижней и верхней границей
    "missing", # цены в строке вообще нет (прочерк или "по договоренности")
}

MIN_REASONABLE_AMOUNT = 0 # дешевле нуля услуга стоить не может
SUSPICIOUS_CHEAP_AMOUNT = 50 # все, что дешевле 50 рублей, скорее всего заглушка или цена за винт
MAX_REASONABLE_AMOUNT = 150000 # рабочий порог для ручной проверки, не доказанная граница цен

TABLE_NAMES = ["archive", "metrics", "errors", "benchmarks", "gold", "restarts"] # все таблицы дашборда: четыре обязательные и две, которые появятся позже

TABLE_SPECS = { # описываем каждую таблицу один раз: где ее файл, какие колонки нужны и как их чистить
    "archive": {
        "file_name": "archive_stats.csv", # имя файла внутри папки data
        "required_columns": ["site_id", "split", "found_urls", "downloaded", "parsed", "rejected"], # без этих колонок таблица бесполезна
        "number_columns": ["found_urls", "downloaded", "parsed", "rejected"], # эти колонки должны стать числами
        "text_columns": ["site_id", "split"], # а эти - обычный текст без лишних пробелов
        "bool_columns": [], # в архиве логических колонок нет
    },
    "metrics": {
        "file_name": "metrics_by_site.csv", # файл с метриками обоих методов
        "required_columns": [ # если хотя бы одной колонки нет, таблица не годится
            "method", "site_id", "split", # кто и где
            "precision", "recall", "exact_row_acc", # качество в целом
            "name_acc", "amount_acc", "type_acc", "cond_acc", # качество по отдельным полям
            "site_success", # удалось ли разобрать сайт целиком
        ],
        "number_columns": ["precision", "recall", "exact_row_acc", "name_acc", "amount_acc", "type_acc", "cond_acc"], # семь числовых метрик
        "text_columns": ["method", "site_id", "split"], # методы и сайты сравниваем как текст
        "bool_columns": ["site_success"], # True/False: удалось ли разобрать сайт целиком
    },
    "errors": {
        "file_name": "errors_catalog.csv", # файл с разобранными ошибками парсеров
        "required_columns": ["error_id", "site_id", "method", "error_type", "raw_text", "gold_answer", "method_answer", "root_cause", "import_impact"], # все поля карточки ошибки
        "number_columns": [], # чисел в каталоге ошибок нет
        "text_columns": ["error_id", "site_id", "method", "error_type"], # по этим полям фильтруем и группируем
        "bool_columns": [], # логических колонок нет
    },
    "benchmarks": {
        "file_name": "benchmarks.csv", # файл с замерами скорости и памяти
        "required_columns": ["volume_pages", "mode", "seconds", "peak_ram_mb", "pages_per_sec"], # все, что нужно для графика
        "number_columns": ["volume_pages", "seconds", "peak_ram_mb", "pages_per_sec"], # замеры должны быть числами
        "text_columns": ["mode"], # режим запуска - текст
        "bool_columns": [], # логических колонок нет
    },
    "gold": {
        "file_name": "gold_standard.csv", # эталон: размеченные строки прайса
        "required_columns": ["site_id", "split", "url", "row_order", "service_name", "price_type", "amount", "condition"], # без этого строка эталона бесполезна
        "number_columns": ["row_order", "amount"], # номер строки на странице и сумма
        "text_columns": ["site_id", "split", "url", "service_name", "price_type", "condition"], # остальное - текст
        "bool_columns": [], # логических колонок нет
        "optional": True, # файл появится, когда команда начнет разметку
    },
    "restarts": {
        "file_name": "restart_checks.csv", # проверка остановки и возобновления
        "required_columns": ["mode", "volume_pages", "stopped_at_share", "duplicates", "losses"], # минимум, чтобы показать итог
        "number_columns": ["volume_pages", "stopped_at_share", "duplicates", "losses"], # все числа приводим к числам
        "text_columns": ["mode"], # режим запуска
        "bool_columns": [], # логических колонок нет
        "optional": True, # появится после экспериментов из Части 2
    },
}

MIN_GOLD_ROWS = 120 # по заданию эталон минимум на 120 предложений
TARGET_GOLD_ROWS = 200 # рабочая цель 180-250, для прогресс-бара берем круглое 200


def parse_amount(raw_amount): # аккуратно превращаем сумму в число: "1 500", "1500,00", "по договоренности" и пустое место
    if raw_amount is None: # пустая ячейка могла прийти как None
        return None # значит суммы нет
    text = str(raw_amount).strip().lower() # приводим к строке и нижнему регистру, чтобы поймать и "RUB", и "Руб."
    if text == "" or text in {"nan", "none", "n/a", "na", "-"}: # пусто или там "значения нет"
        return None # значит суммы нет
    for currency_mark in ("₽", "руб.", "руб", "р.", "rub"): # бывает, что сумма в CSV склеена с валютой
        text = text.replace(currency_mark, "") # просто выкидываем обозначение валюты
    text = text.replace("\u00a0", "").replace(" ", "").replace(",", ".") # убираем пробелы (и неразрывный) и меняем запятую на точку
    try:
        value = float(text)
        return value if math.isfinite(value) else None # NaN/inf не являются ценами
    except ValueError:
        return None # не число - считаем, что суммы нет, и не роняем программу


def to_number_column(series): # прогоняем целую колонку через parse_amount
    return series.map(parse_amount).astype("float64") # мусор станет NaN, а суммы и средние посчитаются нормально


def to_bool_column(series): # превращаем колонку вида True/False, "да"/"нет", 1/0 в настоящие True/False
    if series.dtype == bool: # pandas уже прочитал ее как логическую - ничего не делаем
        return series
    text = series.astype(str).str.strip().str.lower() # все значения в нижний регистр и без пробелов
    return text.isin(["true", "1", "1.0", "yes", "y", "да"]) # что похоже на "да" - True, остальное - False


def read_csv_from_source(source): # читаем CSV и с диска, и из файла, который загрузили в браузере
    if isinstance(source, Path): # пришел путь к файлу на диске
        raw_bytes = source.read_bytes() # читаем файл как набор байт
    else: # иначе это файл из st.file_uploader
        raw_bytes = source.getvalue() # у него тоже можно взять байты
    for encoding_name in ("utf-8-sig", "cp1251"): # сначала UTF-8 (так сохраняет Google Sheets), потом cp1251 (так сохраняет Excel на Windows)
        try:
            csv_text = raw_bytes.decode(encoding_name) # пробуем расшифровать байты в текст
            return pd.read_csv(io.StringIO(csv_text)) # читаем CSV из строки и выходим из функции
        except UnicodeDecodeError: # эта кодировка не подошла, пробуем следующую
            continue
    raise ValueError("не удалось определить кодировку файла (пробовали utf-8 и cp1251)") # обе не подошли - сообщаем


def prepare_table(table, spec): # приводим прочитанный CSV к тому же виду, что и демо-таблица
    missing_columns = [column for column in spec["required_columns"] if column not in table.columns] # ищем обязательные колонки, которых нет
    if missing_columns: # чего-то не хватает
        raise ValueError("нет колонок: " + ", ".join(missing_columns)) # говорим, каких именно
    for column_name in spec["number_columns"]: # числовые колонки
        table[column_name] = to_number_column(table[column_name]) # превращаем в числа
    for column_name in spec["text_columns"]: # текстовые колонки
        table[column_name] = table[column_name].astype(str).str.strip() # делаем текст и убираем случайные пробелы
    for column_name in spec["bool_columns"]: # логические колонки
        table[column_name] = to_bool_column(table[column_name]) # приводим к True/False
    return table # отдаем очищенную таблицу


def validate_single_price_row(price_row): # проверяем одну строку прайса и возвращаем список найденных проблем
    found_problems_list = [] # сюда складываем все косяки этой строки

    raw_service_name = price_row.get("service_name", "") # достаем название услуги
    service_name = "" if pd.isna(raw_service_name) else str(raw_service_name).strip() # NaN превращаем в пустую строку, остальное чистим от пробелов
    if len(service_name) < 3 or service_name.isdigit(): # название короче 3 символов или там одни цифры
        found_problems_list.append("Подозрительное название услуги") # значит распарсилось что-то не то

    raw_price_type = price_row.get("price_type") # достаем тип цены
    price_type = "" if pd.isna(raw_price_type) else str(raw_price_type).strip() # NaN превращаем в пустую строку, остальное чистим
    if price_type not in ALLOWED_PRICE_TYPE_NAMES: # такого типа нет в нашем утвержденном списке
        found_problems_list.append("Неизвестный тип цены") # значит парсер выдал что-то левое

    amount = parse_amount(price_row.get("amount")) # достаем сумму и сразу превращаем ее в число или None
    is_amount_present = amount is not None # флаг "сумма вообще есть"

    if price_type == "missing" and is_amount_present: # тип "цены нет", а число почему-то записано
        found_problems_list.append("Для missing указана числовая сумма") # тип и сумма друг другу противоречат

    if price_type in {"exact", "from"} and (not is_amount_present or amount <= MIN_REASONABLE_AMOUNT): # тут цена должна быть положительной
        found_problems_list.append("Для exact/from сумма должна быть > 0") # а ее нет, она ноль или отрицательная

    if price_type in {"exact", "from"} and is_amount_present and MIN_REASONABLE_AMOUNT < amount <= SUSPICIOUS_CHEAP_AMOUNT: # цена мелкая, но положительная
        found_problems_list.append("Подозрительно низкая сумма (1-50 ₽)") # обычно это заглушка, а не цена ремонта

    if price_type in {"free", "cond_free"} and (not is_amount_present or amount != 0): # бесплатная услуга, но сумма не ноль
        found_problems_list.append("Для бесплатной услуги сумма != 0") # фиксируем несоответствие

    if is_amount_present and (amount < MIN_REASONABLE_AMOUNT or amount > MAX_REASONABLE_AMOUNT): # сумма вне разумного диапазона
        found_problems_list.append("Сумма вне разумного диапазона (0..150 000 ₽)") # скорее всего захватили лишние цифры

    raw_condition_text = price_row.get("condition", "") # достаем текст условия применения цены
    condition_text = "" if pd.isna(raw_condition_text) else str(raw_condition_text).strip() # NaN превращаем в пустую строку
    if price_type == "cond_free" and condition_text == "": # условный ноль, а условие потеряли
        found_problems_list.append("Условный ноль без текста условия") # тогда клиент решит, что бесплатно всегда

    raw_page_url = price_row.get("url", "") # достаем ссылку на исходную страницу
    page_url = "" if pd.isna(raw_page_url) else str(raw_page_url).strip().lower() # NaN превращаем в пустую строку, ссылку приводим к нижнему регистру
    if urlsplit(page_url).scheme not in {"http", "https"} or not urlsplit(page_url).hostname: # ссылка должна начинаться с нормального протокола
        found_problems_list.append("Некорректный URL") # иначе на защите не докажем, откуда взялась цена

    if price_type == "range":
        upper = parse_amount(price_row.get("amount_max"))
        if amount is None or upper is None or upper < amount:
            found_problems_list.append("Неверные границы диапазона")
    return found_problems_list # пустой список значит, что строка прошла проверку


def check_price_rows_table(price_rows_table): # прогоняем валидатор по всей таблице и собираем отчет
    missing_columns = [column for column in ["service_name", "price_type", "amount"] if column not in price_rows_table.columns] # для проверки нужен минимум этих колонок
    if missing_columns: # если их нет
        return None, "в файле нет колонок: " + ", ".join(missing_columns) # возвращаем текст ошибки вместо отчета

    report_rows_list = [] # сюда собираем по одной строке отчета на каждую строку прайса
    for row_index, price_row in price_rows_table.iterrows(): # идем по строкам исходной таблицы
        problems = validate_single_price_row(price_row) # проверяем одну строку
        report_rows_list.append({ # записываем результат проверки этой строки
            "row": row_index + 2, # +2, потому что первая строка CSV - заголовок, а нумерация в pandas с нуля
            "service_name": price_row.get("service_name", ""), # название услуги, чтобы было понятно, о чем речь
            "problems": " | ".join(problems), # все найденные проблемы через разделитель
            "status": "ок" if problems == [] else "проверить", # короткий статус для фильтра
        })
    return pd.DataFrame(report_rows_list, columns=["row", "service_name", "problems", "status"]), "" # отчет и пустая строка вместо ошибки


def create_demo_tables(): # собираем демонстрационные таблицы на случай, пока реальные CSV не готовы
    archive_rows_list = [ # по одной строке на сайт: сколько нашли, скачали и разобрали
        {"site_id": "astar", "split": "train", "found_urls": 18, "downloaded": 17, "parsed": 15, "rejected": 2}, # 1 страницу не скачали, 2 скачали но не разобрали
        {"site_id": "bsn_remont", "split": "train", "found_urls": 22, "downloaded": 20, "parsed": 18, "rejected": 2}, # 2 страницы не скачали
        {"site_id": "tex_lab", "split": "train", "found_urls": 15, "downloaded": 14, "parsed": 14, "rejected": 0}, # все скачали и все разобрали
        {"site_id": "notebook_pro", "split": "holdout", "found_urls": 14, "downloaded": 13, "parsed": 12, "rejected": 1}, # отложенный сайт 1
        {"site_id": "fix_mac", "split": "holdout", "found_urls": 12, "downloaded": 11, "parsed": 9, "rejected": 2}, # отложенный сайт 2, самый кривой
    ]
    archive_stats_table = pd.DataFrame(archive_rows_list) # список словарей превращаем в таблицу

    metrics_rows_list = [ # метрики качества: каждый метод на каждом сайте
        {"method": "Метод 1 (Regex / текст)", "site_id": "astar", "split": "train", "precision": 0.78, "recall": 0.65, "exact_row_acc": 0.54, "name_acc": 0.81, "amount_acc": 0.85, "type_acc": 0.72, "cond_acc": 0.45, "site_success": True},
        {"method": "Метод 1 (Regex / текст)", "site_id": "bsn_remont", "split": "train", "precision": 0.74, "recall": 0.61, "exact_row_acc": 0.50, "name_acc": 0.79, "amount_acc": 0.82, "type_acc": 0.68, "cond_acc": 0.40, "site_success": True},
        {"method": "Метод 1 (Regex / текст)", "site_id": "tex_lab", "split": "train", "precision": 0.81, "recall": 0.70, "exact_row_acc": 0.60, "name_acc": 0.85, "amount_acc": 0.88, "type_acc": 0.75, "cond_acc": 0.52, "site_success": True},
        {"method": "Метод 1 (Regex / текст)", "site_id": "notebook_pro", "split": "holdout", "precision": 0.71, "recall": 0.58, "exact_row_acc": 0.46, "name_acc": 0.75, "amount_acc": 0.80, "type_acc": 0.64, "cond_acc": 0.38, "site_success": True},
        {"method": "Метод 1 (Regex / текст)", "site_id": "fix_mac", "split": "holdout", "precision": 0.55, "recall": 0.42, "exact_row_acc": 0.31, "name_acc": 0.62, "amount_acc": 0.70, "type_acc": 0.50, "cond_acc": 0.25, "site_success": False},
        {"method": "Метод 2 (HTML-структура)", "site_id": "astar", "split": "train", "precision": 0.92, "recall": 0.88, "exact_row_acc": 0.81, "name_acc": 0.94, "amount_acc": 0.95, "type_acc": 0.89, "cond_acc": 0.82, "site_success": True},
        {"method": "Метод 2 (HTML-структура)", "site_id": "bsn_remont", "split": "train", "precision": 0.89, "recall": 0.84, "exact_row_acc": 0.76, "name_acc": 0.91, "amount_acc": 0.93, "type_acc": 0.86, "cond_acc": 0.78, "site_success": True},
        {"method": "Метод 2 (HTML-структура)", "site_id": "tex_lab", "split": "train", "precision": 0.94, "recall": 0.90, "exact_row_acc": 0.85, "name_acc": 0.96, "amount_acc": 0.97, "type_acc": 0.92, "cond_acc": 0.86, "site_success": True},
        {"method": "Метод 2 (HTML-структура)", "site_id": "notebook_pro", "split": "holdout", "precision": 0.87, "recall": 0.81, "exact_row_acc": 0.73, "name_acc": 0.89, "amount_acc": 0.91, "type_acc": 0.84, "cond_acc": 0.75, "site_success": True},
        {"method": "Метод 2 (HTML-структура)", "site_id": "fix_mac", "split": "holdout", "precision": 0.76, "recall": 0.69, "exact_row_acc": 0.58, "name_acc": 0.80, "amount_acc": 0.84, "type_acc": 0.72, "cond_acc": 0.61, "site_success": True},
    ]
    metrics_by_site_table = pd.DataFrame(metrics_rows_list) # таблица метрик

    errors_rows_list = [ # три показательные ошибки; в реальном каталоге по заданию их должно быть 15+
        {
            "error_id": "ERR-01",
            "site_id": "astar",
            "method": "Метод 1 (Regex / текст)",
            "error_type": "Потеря условия условного нуля",
            "raw_text": "Диагностика ноутбука - 0 руб. при дальнейшем ремонте",
            "gold_answer": "amount=0, price_type=cond_free, condition='при дальнейшем ремонте'",
            "method_answer": "amount=0, price_type=free, condition=None",
            "root_cause": "Регулярка забирает число и валюту, но обрывается до хвоста с условием",
            "import_impact": "Клиент думает, что диагностика бесплатна даже при отказе от ремонта",
        },
        {
            "error_id": "ERR-02",
            "site_id": "bsn_remont",
            "method": "Метод 1 (Regex / текст)",
            "error_type": "Пропуск строки без цены (missing)",
            "raw_text": "Восстановление цепей питания после залития - по согласованию",
            "gold_answer": "amount=None, price_type=missing, condition='по согласованию'",
            "method_answer": "Строка не извлечена",
            "root_cause": "Метод 1 срабатывает только при наличии цифр и валюты в строке",
            "import_impact": "Услуга полностью пропадает из каталога при импорте",
        },
        {
            "error_id": "ERR-03",
            "site_id": "fix_mac",
            "method": "Метод 2 (HTML-структура)",
            "error_type": "Нестандартная верстка (div-карточки без table)",
            "raw_text": "<div class='card'><h3>Замена матрицы</h3><span class='old'>6500</span><b>4900 ₽</b></div>",
            "gold_answer": "service='Замена матрицы', amount=4900, price_type=exact",
            "method_answer": "service='Замена матрицы', amount=6500, price_type=exact",
            "root_cause": "Парсер взял первый числовой тег внутри карточки (старую цену)",
            "import_impact": "Завышение цены в каталоге на 33% (6500 ₽ вместо 4900 ₽)",
        },
    ]
    errors_catalog_table = pd.DataFrame(errors_rows_list) # таблица каталога ошибок

    benchmarks_rows_list = [ # замеры из Части 2: один процесс против multiprocessing
        {"volume_pages": 50, "mode": "1 процесс", "seconds": 4.2, "peak_ram_mb": 68, "pages_per_sec": 11.9},
        {"volume_pages": 50, "mode": "Multiprocessing (4 workers)", "seconds": 2.1, "peak_ram_mb": 195, "pages_per_sec": 23.8},
        {"volume_pages": 300, "mode": "1 процесс", "seconds": 25.4, "peak_ram_mb": 84, "pages_per_sec": 11.8},
        {"volume_pages": 300, "mode": "Multiprocessing (4 workers)", "seconds": 8.6, "peak_ram_mb": 240, "pages_per_sec": 34.9},
    ]
    benchmarks_table = pd.DataFrame(benchmarks_rows_list) # таблица бенчмарков

    return { # отдаем все таблицы одним словарем
        "archive": archive_stats_table,
        "metrics": metrics_by_site_table,
        "errors": errors_catalog_table,
        "benchmarks": benchmarks_table,
        "gold": pd.DataFrame(columns=["site_id", "split", "url", "row_order", "service_name", "price_type", "amount", "condition", "labeled_by"]), # эталон пустой: разметку еще не начинали
        "restarts": pd.DataFrame(columns=["mode", "volume_pages", "stopped_at_share", "duplicates", "losses"]), # перезапуски тоже пустые
    }


def create_demo_price_rows(): # демонстрационный набор строк прайса, чтобы валидатор было видно в работе
    return pd.DataFrame([ # каждая строка - типичный случай из ремонта ноутбуков
        {"service_name": "Замена матрицы", "price_type": "exact", "amount": 4900, "condition": "", "url": "https://fix-mac.ru/price"},
        {"service_name": "Чистка системы охлаждения", "price_type": "from", "amount": "2500", "condition": "", "url": "https://fix-mac.ru/price"},
        {"service_name": "Диагностика", "price_type": "cond_free", "amount": 0, "condition": "при дальнейшем ремонте", "url": "https://astar.ru/services"},
        {"service_name": "Выезд курьера", "price_type": "free", "amount": 0, "condition": "", "url": "https://bsn-remont.ru/price"},
        {"service_name": "Восстановление после залития", "price_type": "missing", "amount": "по договоренности", "condition": "", "url": "https://bsn-remont.ru/price"},
        {"service_name": "Диагностика", "price_type": "cond_free", "amount": 0, "condition": "", "url": "https://astar.ru/services"}, # кривая: условие потеряли
        {"service_name": "Выезд курьера", "price_type": "free", "amount": 500, "condition": "", "url": "https://bsn-remont.ru/price"}, # кривая: у бесплатного не ноль
        {"service_name": "Замена винта крепления", "price_type": "exact", "amount": 25, "condition": "", "url": "https://tex-lab.ru/price"}, # кривая: цена за винт вместо цены ремонта
        {"service_name": "Па", "price_type": "exact", "amount": 1.0, "condition": "", "url": "www.tex-lab.ru"}, # кривая: короткое имя, цена-заглушка и битый URL
    ])


def load_one_table(file_path, spec, demo_table): # пробуем взять реальный CSV, а при любой проблеме отдаем демо и объяснение
    if not file_path.exists(): # файла пока нет, команда его еще не положила
        return demo_table, f"{spec['file_name']}: файла нет - показываю демо" # отдаем демо и пишем, почему
    try:
        return prepare_table(read_csv_from_source(file_path), spec), "" # читаем, чистим и отдаем реальную таблицу
    except Exception as error: # битая кодировка, нет колонок, мусор внутри - дашборд ронять нельзя
        return demo_table, f"{spec['file_name']}: {error} - показываю демо" # отдаем демо и текст проблемы


def files_signature(data_folder): # "отпечаток" папки data: меняется, когда файлы появились или их перезаписали
    signature = [] # сюда складываем тройки: имя файла, время изменения, размер
    for table_name in TABLE_NAMES: # идем по всем четырем таблицам
        file_path = data_folder / TABLE_SPECS[table_name]["file_name"] # путь к конкретному файлу
        if file_path.exists(): # если файл есть
            file_stat = file_path.stat() # берем его характеристики
            signature.append((TABLE_SPECS[table_name]["file_name"], file_stat.st_mtime, file_stat.st_size)) # время и размер меняются при перезаписи
    return tuple(signature) # кортеж удобно использовать как ключ кэша


@st.cache_data(show_spinner=False) # кэшируем чтение файлов, чтобы каждый клик по фильтру не перечитывал диск
def load_dashboard_tables(data_folder_text, data_signature, demo_mode=False): # data_signature внутри не нужен, он только заставляет кэш сбрасываться при новых файлах
    data_folder = Path(data_folder_text) # превращаем строку обратно в путь
    demo_tables = create_demo_tables() # демо-таблицы пригодятся, если какой-то файл не загрузится
    loaded_tables = {} # сюда собираем итоговые таблицы
    data_notices = [] # сюда складываем пояснения, какие файлы не подошли

    for table_name in TABLE_NAMES: # идем по всем четырем таблицам
        spec = TABLE_SPECS[table_name] # описание конкретной таблицы
        file_path = data_folder / spec["file_name"] # путь к ее CSV
        table, notice = load_one_table(file_path, spec, demo_tables[table_name]) # пытаемся загрузить реальные данные
        if notice and not demo_mode:
            table = pd.DataFrame(columns=spec["required_columns"])
            notice = notice.replace("показываю демо", "реальных данных нет")
        loaded_tables[table_name] = table # запоминаем результат
        if notice != "" and not spec.get("optional", False): # про необязательные файлы не шумим
            data_notices.append(notice)

    return loaded_tables, data_notices # отдаем таблицы и список проблем


def collect_all_site_ids(*tables): # собираем список сайтов из всех таблиц сразу
    site_ids = set() # множество само уберет дубликаты
    for table in tables: # идем по всем переданным таблицам
        if "site_id" in table.columns: # если в таблице вообще есть колонка сайта
            site_ids.update(table["site_id"].dropna().astype(str)) # добавляем все ее значения
    return sorted(site_ids) # отдаем по алфавиту


demo_mode = st.sidebar.checkbox("Показывать демо вместо отсутствующих данных", value=False)
dashboard_tables, data_notices = load_dashboard_tables(str(data_folder_path), files_signature(data_folder_path), demo_mode) # читаем данные при старте, результат кэшируется
archive_table = dashboard_tables["archive"] # статистика сборщика по сайтам
metrics_table = dashboard_tables["metrics"] # метрики качества двух методов
errors_table = dashboard_tables["errors"] # каталог разобранных ошибок
benchmarks_table = dashboard_tables["benchmarks"] # замеры скорости и памяти
gold_table = dashboard_tables["gold"] # эталон: размеченные строки прайса
restarts_table = dashboard_tables["restarts"] # проверки остановки и возобновления

st.title("Кейс 05 (Яндекс): извлечение прайс-листов из HTML") # главный крупный заголовок страницы

required_table_names = [table_name for table_name in TABLE_NAMES if not TABLE_SPECS[table_name].get("optional", False)] # четыре обязательные таблицы
existing_files_count = sum((data_folder_path / TABLE_SPECS[table_name]["file_name"]).exists() for table_name in required_table_names) # сколько из них реально лежит в data/
if existing_files_count == 0: # папка data/ пока пустая
    st.info("Реальные результаты ещё не добавлены. Демо включается отдельно в боковой панели." if not demo_mode else "ДЕМО: демонстрационные цифры не являются результатами проекта.")
elif data_notices: # файлы есть, но не все прочитались
    notices_text = "Не все взято из папки data/:\n" + "\n".join(f"- {notice}" for notice in data_notices) # каждый косяк отдельным пунктом
    st.warning(notices_text) # показываем, что именно подставили демо-данными
else: # все четыре файла на месте и прочитались
    st.caption("Данные: все четыре таблицы загружены из папки data/") # короткая справка для зрителя

st.sidebar.header("Фильтры") # заголовок левой панели

all_site_ids = collect_all_site_ids(archive_table, metrics_table, errors_table) # сайты берем из всех таблиц, чтобы фильтр не обнулялся
selected_site_ids = st.sidebar.multiselect( # выпадающий список, где можно выбрать несколько сайтов сразу
    label="Сайты",
    options=all_site_ids,
    default=all_site_ids, # по умолчанию выбраны все сайты
)

all_method_names = sorted(metrics_table["method"].dropna().unique()) # все методы, которые вообще встречаются в метриках
selected_method_names = st.sidebar.multiselect( # фильтр по методам разбора
    label="Методы разбора",
    options=all_method_names,
    default=all_method_names, # по умолчанию оба метода
)

selected_split_option = st.sidebar.radio( # переключатель выборки
    label="Выборка",
    options=["Все", "train", "holdout"],
    index=0, # по умолчанию первая кнопка
)

is_metric_site_chosen = metrics_table["site_id"].isin(selected_site_ids) # помечаем строки метрик, чьи сайты выбраны
is_metric_method_chosen = metrics_table["method"].isin(selected_method_names) # помечаем строки, чьи методы выбраны
filtered_metrics_table = metrics_table[is_metric_site_chosen & is_metric_method_chosen] # оставляем строки, подошедшие под оба фильтра
if selected_split_option != "Все": # если выбран конкретный тип выборки
    filtered_metrics_table = filtered_metrics_table[filtered_metrics_table["split"] == selected_split_option] # сужаем до него

tab_names_list = [ # заголовки главных вкладок
    "1. Состав архива и статусы",
    "2. Качество методов (Пилот и Holdout)",
    "3. Каталог ошибок и правила импорта",
    "4. Big Data: скорость и перезапуск",
    "5. Эталон и разметка",
]
archive_tab, quality_tab, errors_tab, bigdata_tab, gold_tab = st.tabs(tab_names_list) # создаем вкладки и раскладываем их по переменным

with archive_tab: # первая вкладка: сколько страниц нашли, скачали и разобрали
    st.subheader("Воронка сбора и статусы страниц")

    is_archive_site_chosen = archive_table["site_id"].isin(selected_site_ids) # фильтруем архив по выбранным сайтам
    filtered_archive_table = archive_table[is_archive_site_chosen] # сохраняем результат
    if selected_split_option != "Все": # если включен фильтр по train/holdout
        filtered_archive_table = filtered_archive_table[filtered_archive_table["split"] == selected_split_option] # оставляем нужную выборку

    if len(filtered_archive_table) == 0: # после фильтрации ничего не осталось
        st.warning("Нет данных по архиву: выбери хотя бы один сайт в фильтрах слева.") # подсказываем, что делать
    else: # данные есть, считаем суммы
        total_found_urls = int(filtered_archive_table["found_urls"].sum()) # сколько ссылок на прайсы нашли
        total_downloaded_pages = int(filtered_archive_table["downloaded"].sum()) # сколько страниц скачали
        total_parsed_pages = int(filtered_archive_table["parsed"].sum()) # сколько страниц разобрали
        total_rejected_pages = int(filtered_archive_table["rejected"].sum()) # сколько скачали, но разобрать не смогли

        col_found, col_downloaded, col_parsed, col_rejected = st.columns(4) # делим экран на четыре колонки
        col_found.metric("Найдено URL", total_found_urls) # первая карточка
        col_downloaded.metric("Загружено HTML", total_downloaded_pages) # вторая карточка
        col_parsed.metric("Успешно разобрано", total_parsed_pages) # третья карточка
        col_rejected.metric("Отклонено / ошибки", total_rejected_pages) # четвертая карточка

        not_downloaded_pages = total_found_urls - total_downloaded_pages # сколько страниц не удалось даже скачать
        st.caption( # одной строкой показываем всю арифметику воронки
            f"Найдено {total_found_urls}, скачано {total_downloaded_pages} (не скачано {not_downloaded_pages}), "
            f"разобрано {total_parsed_pages} + отклонено {total_rejected_pages}"
        )
        if total_parsed_pages + total_rejected_pages != total_downloaded_pages: # проверяем, что воронка сходится
            st.warning("Воронка не сходится: разобрано + отклонено не равно скачано. Проверь, как в архиве считается rejected.") # значит данные друг другу противоречат

        st.dataframe(filtered_archive_table, width="stretch", hide_index=True) # подробная таблица по сайтам

with quality_tab: # вторая вкладка: сравнение Метода 1 и Метода 2
    st.subheader("Сравнение Метода 1 и Метода 2")

    metric_column_names = TABLE_SPECS["metrics"]["number_columns"] + [c for c in ["currency_acc", "unit_acc", "amount_max_acc"] if c in filtered_metrics_table.columns] # семь числовых метрик, их и усредняем

    if len(filtered_metrics_table) == 0: # пользователь снял все сайты или все методы
        st.warning("Нет метрик под выбранные фильтры: выбери хотя бы один сайт и один метод.") # предупреждаем вместо пустой таблицы
    else: # строки есть, считаем средние
        average_metrics_by_method = filtered_metrics_table.groupby("method")[metric_column_names].mean() # среднее по каждому методу
        summary_metrics_table = average_metrics_by_method.round(3).reset_index() # округляем и возвращаем method в колонку

        st.dataframe(summary_metrics_table, width="stretch", hide_index=True) # сводная таблица сравнения

        if "parser_version" in filtered_metrics_table.columns: # команда передала версию парсера
            parser_versions = sorted(filtered_metrics_table["parser_version"].astype(str).unique()) # все версии в выборке
            st.caption("Версия парсера: " + ", ".join(parser_versions)) # чтобы было видно, чьи это цифры

        st.markdown("**Точность по отдельным полям и полностью верным строкам**") # подпись перед графиком
        chart_metrics_table = summary_metrics_table.set_index("method")[metric_column_names] # метод станет подписями оси X
        st.bar_chart(chart_metrics_table) # столбчатый график сравнения двух методов

        detail_fields = {
            "service_name": "Название", "price_type": "Тип цены", "amount": "Сумма",
            "amount_max": "Верхняя граница", "currency": "Валюта", "unit": "Единица",
            "condition": "Условие", "exact_row": "Полностью верная строка",
        }
        if {"gold_count", "pred_count", "exact_count"}.issubset(filtered_metrics_table.columns):
            detail_rows = []
            for method, group in filtered_metrics_table.groupby("method"):
                gold_count = group["gold_count"].sum()
                pred_count = group["pred_count"].sum()
                for field, label in detail_fields.items():
                    count_column = "exact_count" if field == "exact_row" else field + "_correct"
                    if count_column not in group.columns:
                        continue
                    correct = group[count_column].sum()
                    detail_rows.append({"Метод": method, "Поле": label,
                        "Precision micro": correct / pred_count if pred_count else 0,
                        "Recall micro": correct / gold_count if gold_count else 0})
            if detail_rows:
                st.markdown("**Precision и recall по каждому полю и целой строке (micro)**")
                st.dataframe(pd.DataFrame(detail_rows).round(3), width="stretch", hide_index=True)


    st.markdown("**Отложенная выборка (Holdout): среднее по сайтам и доля успешно разобранных сайтов**") # блок проверки на закрытых сайтах
    is_holdout_row = metrics_table["split"] == "holdout" # отложенные сайты, независимо от переключателя слева
    is_holdout_method_chosen = metrics_table["method"].isin(selected_method_names) # учитываем выбранные методы
    holdout_metrics_table = metrics_table[is_holdout_row & is_holdout_method_chosen & metrics_table["site_id"].isin(selected_site_ids)] # только отложенные строки выбранных методов

    if len(holdout_metrics_table) == 0: # не выбран ни один метод или отложенных сайтов нет
        st.info("Выбери хотя бы один метод слева, чтобы увидеть сводку по отложенным сайтам.") # подсказка
    else: # данные есть, считаем средние
        holdout_columns_to_average = ["precision", "recall", "exact_row_acc", "site_success"] # для True/False среднее равно доле True
        holdout_averages = holdout_metrics_table.groupby("method")[holdout_columns_to_average].mean() # средние по отложенным сайтам
        holdout_summary_table = holdout_averages.round(3).reset_index() # округляем и возвращаем method в колонку

        readable_holdout_column_names = { # переименовываем колонки в понятные человеку
            "precision": "mean_precision", # средний Precision
            "recall": "mean_recall", # средний Recall
            "exact_row_acc": "mean_exact_row", # средняя доля полностью верных строк
            "site_success": "parsed_sites_share", # доля сайтов, разобранных целиком
        }
        holdout_summary_table = holdout_summary_table.rename(columns=readable_holdout_column_names) # применяем новые имена
        st.dataframe(holdout_summary_table, width="stretch", hide_index=True) # итоговая таблица по отложенной выборке
        counts = ["tp", "gold_count", "pred_count", "exact_count"]
        if all(c in holdout_metrics_table.columns for c in counts):
            totals = holdout_metrics_table.groupby("method")[counts].sum()
            totals["micro_precision"] = totals["tp"].div(totals["pred_count"].replace(0, float("nan"))).fillna(0)
            totals["micro_recall"] = totals["tp"].div(totals["gold_count"].replace(0, float("nan"))).fillna(0)
            totals["micro_exact_row"] = totals["exact_count"].div(totals["gold_count"].replace(0, float("nan"))).fillna(0)
            st.markdown("**Общий результат по строкам отложенных сайтов (micro)**")
            st.dataframe(totals.reset_index(), width="stretch", hide_index=True)
        else:
            st.info("Для общего результата по строкам нужны tp, gold_count, pred_count, exact_count из модуля оценки.")



with errors_tab: # третья вкладка: каталог ошибок, регламент импорта и проверка строк
    st.subheader("Каталог разобранных ошибок парсинга")
    st.caption(f"Записей в каталоге: {len(errors_table)}, по заданию нужно 15+.") # число берем из данных, а не пишем руками

    is_error_site_chosen = errors_table["site_id"].isin(selected_site_ids) # отбираем ошибки по выбранным сайтам
    is_error_method_chosen = errors_table["method"].isin(selected_method_names) # и по выбранным методам
    filtered_errors_table = errors_table[is_error_site_chosen & is_error_method_chosen] # применяем оба фильтра

    if len(filtered_errors_table) == 0: # под фильтры ошибок не нашлось
        st.info("Для выбранных сайтов и методов записей в каталоге ошибок нет.") # спокойно сообщаем об этом
    else: # ошибки есть, даем еще фильтр по типу
        unique_error_types = sorted(filtered_errors_table["error_type"].unique()) # все типы ошибок по алфавиту
        error_type_filter_options = ["Все"] + unique_error_types # пункт "Все" сбрасывает фильтр
        chosen_error_type = st.selectbox("Тип ошибки", error_type_filter_options) # выпадающий список типов

        if chosen_error_type != "Все": # выбран конкретный тип
            filtered_errors_table = filtered_errors_table[filtered_errors_table["error_type"] == chosen_error_type] # оставляем только его

        st.dataframe(filtered_errors_table, width="stretch", hide_index=True) # таблица с примерами ошибок

    st.markdown("### Регламент импорта прайс-листа (автоимпорт vs ручная проверка)") # выводы для бизнеса
    auto_import_column, manual_review_column = st.columns(2) # две колонки: слева автоимпорт, справа ручная проверка

    auto_import_rules_text = ( # когда прайс можно грузить без человека
        "**Предварительные проверки перед рассмотрением импорта:**\n"
        "- Страница имеет табличную (`<table>`) или регулярную повторяющуюся разметку.\n"
        "- Все суммы попадают в диапазон `0 .. 150 000 ₽`.\n"
        "- Пропуски цен сохранены явно; их допустимая доля определяется по эталону, а не произвольным порогом.\n"
        "- Валидатор ниже не нашел ни одной проблемной строки."
    )
    with auto_import_column: # левая колонка
        st.success(auto_import_rules_text) # зеленая карточка с правилами

    manual_review_rules_text = ( # когда прайс обязательно отдаем человеку
        "**Отправляем на ручную проверку, если:**\n"
        "- На странице найдены перечеркнутые цены / акции / диапазоны (`от ... до ...`).\n"
        "- В одной строке склеены несколько услуг или условий.\n"
        "- Суммы подозрительно малы (`1-50 ₽`) или больше `150 000 ₽`.\n"
        "- Сайт использует нестандартные `div`-блоки без явной привязки услуга - цена."
    )
    with manual_review_column: # правая колонка
        st.warning(manual_review_rules_text) # желтая карточка с правилами

    st.markdown("### Проверка строк перед импортом") # тут валидатор наконец реально работает
    st.caption("Нужны колонки service_name, price_type, amount, condition, url. Покажу строки, которые нельзя импортировать молча.")

    uploaded_price_file = st.file_uploader("CSV с распарсенными строками прайса", type=["csv"]) # пользователь может загрузить свой файл
    if uploaded_price_file is None: # файл не загрузили
        price_rows_table = create_demo_price_rows() # проверяем встроенный демонстрационный набор
        st.caption(f"Файл не загружен, проверяю демонстрационный набор из {len(price_rows_table)} строк.")
    else: # файл загрузили, читаем его
        try:
            price_rows_table = read_csv_from_source(uploaded_price_file) # те же правила чтения, что и для data/
        except Exception as error: # файл битый или в неизвестной кодировке
            price_rows_table = create_demo_price_rows() # откатываемся на демо-набор
            st.error(f"Файл не читается ({error}), проверяю демонстрационный набор.")

    report_table, report_error = check_price_rows_table(price_rows_table) # прогоняем валидатор по всем строкам
    if report_error != "": # в файле нет нужных колонок
        st.error(report_error) # пишем, каких именно
    else: # отчет готов, показываем итог
        problem_rows_table = report_table[report_table["status"] != "ок"] # только проблемные строки
        metric_left, metric_right = st.columns(2) # две карточки с цифрами
        metric_left.metric("Строк проверено", len(report_table)) # сколько всего строк
        metric_right.metric("Строк с проблемами", len(problem_rows_table)) # сколько из них с косяками

        if len(problem_rows_table) == 0: # ни одной проблемы
            st.success("Строки прошли формальную проверку. Это не подтверждает полноту извлечения и не разрешает автоматический импорт без оценки на эталоне.")
        else: # есть что показать
            st.warning("Эти строки нельзя импортировать без ручной проверки:")
            st.dataframe(problem_rows_table, width="stretch", hide_index=True) # список проблемных строк

        with st.expander("Показать все строки с результатом проверки"): # полный отчет прячем под раскрывашку
            st.dataframe(report_table, width="stretch", hide_index=True)

with bigdata_tab: # четвертая вкладка: результаты Части 2
    st.subheader("Производительность архива: 1 процесс vs Multiprocessing")
    if len(benchmarks_table) == 0: # замеров еще нет
        st.info("Замеры производительности пока не добавлены.") # говорим об этом прямо
    else: # замеры есть, показываем таблицу и график
        st.dataframe(benchmarks_table, width="stretch", hide_index=True) # время, память и скорость

        unique_benchmarks_table = benchmarks_table.drop_duplicates(subset=["volume_pages", "mode"], keep="last") # если замеров на пару "объем + режим" несколько, берем последний
        speed_comparison_table = unique_benchmarks_table.pivot( # разворачиваем в формат "строки - объем, столбцы - режим"
            index="volume_pages", # по оси X будут объемы страниц
            columns="mode", # каждый режим станет отдельным цветом
            values="pages_per_sec", # высота столбца - страниц в секунду
        )
        st.bar_chart(speed_comparison_table) # график ускорения от параллельной обработки

        st.markdown("**Остановка и возобновление обработки**") # отдельный блок, а не подпись под графиком
        if len(restarts_table) == 0: # проверки еще не проводили
            st.caption("Проверка остановки и возобновления пока не добавлена.")
        else: # есть данные, показываем таблицу и вердикт
            st.dataframe(restarts_table, width="stretch", hide_index=True) # по одной строке на эксперимент
            total_duplicates = int(restarts_table["duplicates"].sum()) # сколько дублей нашли
            total_losses = int(restarts_table["losses"].sum()) # сколько страниц потеряли
            if total_duplicates + total_losses == 0: # все чисто
                st.success(f"По переданным счётчикам: 0 дублей и 0 потерь; совпадение содержимого проверяется отдельно (проверок: {len(restarts_table)}).")
            else: # есть расхождения
                st.warning(f"Расхождения: дублей {total_duplicates}, потерь {total_losses}. Пока не исправим - импортировать нельзя.")



with gold_tab: # пятая вкладка: эталон и прогресс разметки
    st.subheader("Эталон: сколько уже размечено")

    if len(gold_table) == 0: # разметку еще не начинали
        st.info("Эталон пока не размечен. Правила в docs/labeling_guide.md, шаблон в docs/templates/gold_standard_template.csv")
        st.caption("Нужно минимум 120 строк, рабочая цель 180-250. Размечаем полные разделы, включая строки без цены.")
    else: # данные есть, показываем прогресс
        total_gold_rows = len(gold_table) # всего размечено строк
        st.progress(min(total_gold_rows / TARGET_GOLD_ROWS, 1.0)) # прогресс к рабочей цели
        st.caption(f"Размечено {total_gold_rows} строк: минимум {MIN_GOLD_ROWS}, рабочая цель {TARGET_GOLD_ROWS}.")

        col_rows, col_sites, col_train, col_holdout = st.columns(4) # четыре карточки с цифрами
        col_rows.metric("Строк в эталоне", total_gold_rows) # сколько всего строк
        col_sites.metric("Сайтов", gold_table["site_id"].nunique()) # сколько сайтов покрыто
        col_train.metric("train", int((gold_table["split"] == "train").sum())) # строки обучающей части
        col_holdout.metric("holdout", int((gold_table["split"] == "holdout").sum())) # строки отложенной части

        price_type_counts = gold_table["price_type"].value_counts().rename_axis("price_type").reset_index(name="строк") # сколько строк каждого типа
        st.markdown("**Типы цены в эталоне**")
        st.dataframe(price_type_counts, width="stretch", hide_index=True)

        rows_by_site = gold_table.groupby("site_id").size().rename("строк").reset_index() # сколько строк на каждый сайт
        st.markdown("**Строки по сайтам**")
        st.bar_chart(rows_by_site.set_index("site_id")) # сразу видно, где разметки еще нет
        st.dataframe(rows_by_site, width="stretch", hide_index=True)

        missing_share = float((gold_table["price_type"] == "missing").mean()) # доля строк без цены
        st.caption(f"Доля строк без цены (missing): {missing_share:.0%}")

        if "labeled_by" in gold_table.columns: # размечали несколько человек
            by_labeler = gold_table.groupby("labeled_by").size().rename("строк").reset_index() # сколько строк у каждого
            st.markdown("**Кто сколько разметил**")
            st.dataframe(by_labeler, width="stretch", hide_index=True)

with st.expander("Ограничения и что пока не покрыто"): # честно про границы, а не только удачные примеры
    st.markdown(
        "- В пилоте только страницы с таблицами и повторяющимися блоками: PDF и сайты на JavaScript не берем.\n"
        "- Категория: смартфоны и планшеты; на смешанных страницах выбираем только их разделы.\n"
        "- Черновик разметки не является проверенным эталоном; включённый демо-режим не даёт результатов исследования.\n"
        "- Отложенные сайты не используем для настройки правил парсера.\n"
        "- Настоящие замеры производительности пока не предоставлены; проводить их нужно на локальном архиве."
    )

