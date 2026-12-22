"""Report identifiers in pinned public evidence. No automatic ownership approval."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup
from audit import ROOT, dump, read, sha, verify, write

EXTRA = {
    "usbshop44": ("0", "ИП Французов Владимир Борисович", "440315026383"),
    "ekc": ("0", "ИП Князев Сергей Александрович", "667220336148"),
    "iskra": ("0", "ИП Чернышов Николай Викторович", "772704052845"),
    "pedant": ("0", "Несколько ИП и правообладатель марки", ""),
    "okkazan": ("1", "ИП Самигуллин и ИП Евсеев", ""),
    "pioneer_service": ("1", "ООО «Авторизованный Центр «Пионер Сервис» (политика)", ""),
    "remont_telefonov_spb": ("0", "ООО «Smart Service»", ""),
    "quantumservice": ("0", "ИП Голов И.В.", ""),
    "aiti_nn": ("0", "", ""), "repairmobile": ("0", "", ""),
    "fixit": ("0", "", ""), "redevice": ("0", "", ""),
}
LIMIT = {
    "pedant": "Разные ИП по адресам. 9725000741 относится к правообладателю марки.",
    "okkazan": "В политике указаны два разных ИНН. Нет однозначной связи с исполнителем.",
    "pioneer_service": "Политика сети не устанавливает исполнителя филиала в Новосибирске.",
    "kompyuternaya_spb": "Указан правообладатель сайта. Связь с исполнителем требует сверки.",
    "dilaxy": "Указан оператор персональных данных.",
    "tvoy_servis": "Указан оператор персональных данных.",
    "asc": "В оферте указаны реквизиты ИП. Проверить применимость к казанскому филиалу.",
}


def valid(n):
    def digit(weights):
        return sum(int(a)*b for a,b in zip(n, weights)) % 11 % 10
    if len(n) == 10:
        return digit([2,4,10,3,5,9,4,6,8]) == int(n[-1])
    return (len(n) == 12 and digit([7,2,4,10,3,5,9,4,6,8]) == int(n[-2])
            and digit([3,7,2,4,10,3,5,9,4,6,8]) == int(n[-1]))


def main():
    verify()
    registry = {r["site_id"]: r for r in read("evidence_index.csv")}
    sites = {r["site_id"]: r["split"] for r in read("data/archive.csv")}
    owners, pending = [], []
    ids = defaultdict(set)
    for site, split in sorted(sites.items()):
        r = registry[site]
        assert split == r["split"]
        path = r["snapshot"]
        identity, inn = r["identity"], r["inn"]
        if site == "chinilkin":
            identity, inn = "ИП Хадиева О.И.", "665915341560"
        if site in EXTRA:
            suffix, identity, inn = EXTRA[site]
            path = f"evidence/{site}-{suffix}.html"
        info = json.loads((ROOT/path).with_suffix(".json").read_text())
        raw = (ROOT/path).read_bytes()
        assert sha(raw) == info["sha256"]
        if site not in EXTRA:
            assert sha(raw) == r["sha256"]
        text = " ".join(" ".join(BeautifulSoup(raw, "html.parser").stripped_strings).split())
        mentions = list(dict.fromkeys(x.replace(" ", "") for x in
                         re.findall(r"\bИНН\s*:?\s*((?:\d ?){9,11}\d)\b", text, re.I)))
        if inn:
            assert inn in mentions and valid(inn)
        candidates = mentions if site in ("pedant", "okkazan") else ([inn] if inn else [])
        for n in candidates:
            ids[n].add(split)
        reason = LIMIT.get(site, "ИНН опубликован, связь с исполнителем и аффилированность не проверены."
                           if inn else "В источнике не найден ИНН исполнителя.")
        action = ("Сопоставить исполнителя конкретного филиала с договором и прайсом."
                  if site in ("pedant", "pioneer_service", "asc") else
                  "Получить оферту или заказ-наряд с ИНН исполнителя и привязкой к сайту.")
        if split == "unassigned":
            action += " После проверки определить группу и выборку отдельной версией."
        owners.append(dict(site_id=site, split=split, owner_group="candidate:"+inn if inn else "pending:"+site,
                           ownership_verified="false", identity_candidate=identity, inn_candidate=inn,
                           related_ids=" ".join(candidates), invalid_checksum=" ".join(n for n in candidates if not valid(n)),
                           evidence_url=info["url"], final_url=info["final"], captured_at=info.get("at",info.get("time")),
                           evidence_path=path, sha256=sha(raw), limitation=reason))
        pending.append(dict(item=site, reason=reason, coordinator_action=action))
    cross = {n: sorted(v) for n,v in ids.items() if {"train","holdout"} <= v}
    for n in cross:
        pending.append(dict(item=n, reason="Пересечение ИНН", coordinator_action="Проверить связь и переиздать split."))
    for item, reason, action in [
        ("inputs.json", "team_finish_package отсутствовал. SHA вычислены по git archive.",
         "Сверить inputs.lock.json и адаптеры с оригиналом, включая порядок всех 320 ключей до официального прогона."),
        ("click_s / Ремонт планшетов / 4", "Две суммы 1400 и 1800 имеют статус needs_human_review.",
         "Провести человеческую сверку вариантов и решить вопрос допуска оценки."),
        ("candidate", "Есть только структурная проверка блоков.", "Использовать только для измерения производительности."),
        ("holdout", "HTML просматривались при подготовке границ до фиксации этого аудита.",
         "Учесть историю доступа при утверждении результатов и проверить независимость групп.")]:
        pending.append(dict(item=item, reason=reason, coordinator_action=action))
    write("owners.csv", owners)
    write("pending.csv", pending)
    report = dict(sites=len(owners), individual_candidates=sum(bool(x["inn_candidate"]) for x in owners),
                  multiple=[x["site_id"] for x in owners if not x["inn_candidate"] and x["related_ids"]],
                  no_id=[x["site_id"] for x in owners if not x["related_ids"]],
                  invalid=[x["site_id"] for x in owners if x["invalid_checksum"]],
                  cross_split_ids=cross, verified=Counter(x["ownership_verified"] for x in owners))
    dump("ownership.json", report)
    print(report)


if __name__ == "__main__":
    main()
