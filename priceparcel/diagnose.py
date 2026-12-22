"""Explain observed draft discrepancies for triage. No updates to predictions or labels."""

from .archive import read, write_csv
from pathlib import Path
import json


def diagnose(base):
    src = Path(base) / "errors_catalog.csv"
    rows = read(src)
    for r in rows:
        a = json.loads(r["gold_answer"] or "{}")
        s, i = r["site_id"], int(r["row_order"])
        cause = impact = ""
        if s == "click_s":
            if i == 3:
                cause = "Вариант «с расклейкой» записан буквально. В черновике добавлено «дисплея» из соседнего варианта."
                impact = "Проверить эквивалентность названий. Сумма не меняется."
            else:
                cause = "У перепрошивки нет звёздочки. Черновик применил общую сноску о запчастях и к ней."
                impact = "Спорный охват сноски. Проверить черновик перед импортом."
        elif s == "dilaxy":
            cause = "После суммы находится отдельная подпись о " + (
                "материале и модели." if i == 3 else "расчёте запчасти отдельно."
            )
            impact = "Уточнить состав услуги до показа итоговой цены."
        elif s == "helpservis":
            cause = (
                "В колонке примечаний стоит «От сложности». Текстовый поиск извлёк только сумму."
            )
            impact = "Не фиксировать цену без проверки трудоёмкости."
        elif s == "pioneer_service":
            if i <= 10:
                cause = "Первое число 300 обозначает предоплату. Полная цена находится в последней ячейке."
                impact = (
                    "Вместо "
                    + a.get("amount", "")
                    + ("–" + a["amount_max"] if a.get("amount_max") else "")
                    + " ₽ клиент увидит 300 ₽. Остановить импорт."
                )
            elif i == 11:
                cause = "Название разбито на несколько фрагментов, пояснение о срочности отделилось. Пара пропуск/лишнее относится к одной строке."
                impact = "Проверить вручную условия срочности и коэффициент."
            else:
                cause = (
                    "Вместо денежной суммы указан коэффициент. Потеряно условие «"
                    + a.get("condition", "")
                    + "»."
                )
                impact = "Не выставлять итоговую цену без базы расчёта."
        elif s == "repairmobile":
            cause = "Подпись о стоимости только работы и отдельной оплате деталей расположена вне денежного выражения."
            impact = "Согласовать стоимость детали. Сумма относится к работе."
        elif s == "quantumservice":
            cause = (
                "Надбавка за тачскрин и уточнение после осмотра расположены рядом с базовой ценой."
            )
            impact = (
                "Сохранить условие «"
                + a.get("condition", "")
                + "», не прибавлять надбавку ко всем заказам."
            )
        elif s == "usbshop44":
            if "row" in r["error_type"]:
                cause = "Длинная оговорка о сложности и гарантии осталась в названии. Сходство названий ниже порога 0,6."
                impact = "Сверить пропуск и лишнюю запись по позиции. Не добавлять услугу дважды."
            elif "service_name" in r["error_type"]:
                cause = "Зависимость цены от модели телефона записана в скобках вместе с услугой."
                impact = "Проверить модель и вынести оговорку в условие."
            else:
                cause = "Общая оговорка о запчастях находится за пределами текста услуги."
                impact = "Отдельно показать стоимость деталей."
        if cause:
            r.update(
                root_cause=cause, import_impact=impact, review_status="AI_analysis_pending_human"
            )
    if rows:
        write_csv(src, rows, list(rows[0]))


if __name__ == "__main__":
    diagnose("data/preview")
