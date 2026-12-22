# Парсер A 1.4.3



Из сохранённого HTML извлекает услуги, цены и условия. Не использует сеть и gold.



## Установка и проверка



```bash

python3 -m pip install -r Parcel_A/requirements.txt

python3 -m unittest discover -s Parcel_A -v

```



BeautifulSoup читает HTML, Soup Sieve поддерживает CSS-локаторы. Остальные импорты - стандартная библиотека Python. Корневой requirements.txt предназначен для дашборда, для A не нужен.



## Обычный запуск



```bash

python3 -m Parcel_A.run_train --sources handover/u03/evaluation_sources.csv --root /path/to/unpacked/archive --split train --output /tmp/a.csv

```



`--split`: train по умолчанию, holdout или all. Для восстановления повторить команду с `--resume`. Новый прогон - новый выходной путь.



- parcel.py - извлечение;

- html_reader.py - чтение HTML;

- normalization.py - цены;

- run_train.py - пакетный запуск;

- adapter.py - разбор одного раздела;

- run_final.py - итоговый прогон с фиксацией хэшей;

- verify_restart.py и test_*.py - проверки.



[Итоговая сдача: команды, CSV, проверки](../handover/u03/README.md). Старые CSV и отчёты 1.4.2 сохранены для истории.


