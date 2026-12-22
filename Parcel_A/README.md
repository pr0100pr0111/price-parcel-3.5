# Парсер A - 1.4.2



Извлекает услуги, цены и условия ремонта из сохранённых HTML. Работает с таблицами, списками и карточками. Результат - CSV по стандарту команды.



## Файлы



- parcel.py - основной алгоритм.

- html_reader.py - чтение HTML.

- normalization.py - нормализация цен.

- run_train.py - запуск и восстановление.

- verify_restart.py - проверка остановки.

- benchmark_a.py - замер времени и памяти.

- compare_train.py - сравнение состава train.

- test_*.py - тесты.



## Установка и запуск



Из корня проекта:



python3 -m pip install -r Parcel_A/requirements.txt

python3 -m unittest discover -s Parcel_A -v



Подготовьте архив и пилот по [инструкции](reports/report.md). Затем:



python3 -m Parcel_A.run_train --sources "$archive_dir/data/sources.csv" --pilot "$pilot_dir/data/pilot/sections_u01.json" --output /tmp/predictions_a.csv



При остановке повторите команду с --resume. Для нового запуска с тем же путём используйте --restart.



## Результаты



- 247 предложений, 17 общих с B train-разделов.

- Пилот 37/37, тесты 65/65.

- Новый эталон: 79/79 совпадений на 6 одинаковых разделах; не оценка всего train.

- После перезапуска CSV идентичен непрерывному запуску.

- Holdout не запускался; окончательный общий манифест ждёт согласования.



[CSV](../data/predictions_a.csv) · [Отчёт](reports/report.md) · [Перезапуск](reports/restart.log) · [Тесты](reports/tests.log)


