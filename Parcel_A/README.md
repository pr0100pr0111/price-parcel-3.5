# Парсер A - версия 1.4.2



Парсер извлекает названия услуг, цены и условия ремонта из сохранённых HTML-страниц. Работает с таблицами и карточками услуг. Результат сохраняется в CSV по стандарту команды.



## Основные файлы



- parcel.py - основной алгоритм парсинга.

- html_reader.py - чтение HTML.

- normalization.py - обработка цен и валют.

- run_train.py - запуск на train и сохранение результатов.

- verify_restart.py - проверка восстановления после остановки.

- test_*.py - тесты.



## Запуск



Из корня проекта установите зависимости:



python -m pip install -r Parcel_A/requirements.txt



Подготовьте train-архив по инструкции в [отчёте](reports/v1.4.2/handover.md), затем выполните:



python -m Parcel_A.run_train --sources /tmp/price-parcel-a-team/u02/data/sources.csv --pilot /tmp/price-parcel-a-team/u01/data/pilot/sections_u01.json --output /tmp/a142/baseline.csv



После обработки каждого раздела результаты сохраняются. При ошибке страницы обработка остальных продолжается.



- --resume - продолжить предыдущий запуск.

- --restart - начать заново.



## Тесты



python -m unittest discover -s Parcel_A -v



## Результаты



- Train: 247 предложений из 17 разделов.

- Пилот: 37 из 37.

- Тесты: 65 из 65.

- Перезапуск: без потерь и дублей.

- Holdout не запускался.



Итоговая выгрузка: [predictions_a.csv](../data/predictions_a.csv).

Подробные [правила](reports/v1.4.2/RULES.md) и [результаты проверок](reports/v1.4.2/handover.md).


