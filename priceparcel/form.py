from .archive import digest, pages, read, write_csv, GOLD, Path, json


def build():
    rows = read("review/draft.csv", GOLD)
    hints = {
        "usbshop44": "Сноска о цене без запчастей. Уточни, ко всем ли строкам она относится.",
        "click_s": "Сноска * указывает стоимость работы без запчасти. Проверь, какие строки отмечены звёздочкой.",
        "repairmobile": "В прайсе указана стоимость работы. Запчасть рассчитывается отдельно по модели.",
        "pioneer_service": "Заголовки: наименование, предоплата, ремонт, итого к оплате. Учитывай коэффициенты.",
        "quantumservice": "Проверь надбавки за тачскрин и оговорки об осмотре.",
        "astraservice": "Колонки: работа, сроки, гарантия, стоимость и кнопки.",
    }
    count = {f"u0{x}": 0 for x in range(1, 6)}
    groups = {}
    entries = []
    for p in sorted(pages(), key=lambda p: -sum(x["url"] == p["url"] for x in rows)):
        group = min(count, key=count.get)
        sub = [x for x in rows if x["url"] == p["url"]]
        count[group] += len(sub)
        groups[p["page_id"]] = group
        for n in range(1, p["rows"] + 1):
            entries.append(
                dict(
                    page=p["page_id"],
                    group=group,
                    total=p["rows"],
                    hint=hints.get(p["site_id"], ""),
                    path=p["archive_path"],
                    rows=[r for r in sub if r["row_order"] == str(n)],
                )
            )
    print(count)
    data = dict(entries=entries, cols=GOLD, hash=digest(Path("review/draft.csv").read_bytes())[:16])
    template = Path("templates/review.html").read_text(encoding="utf-8")
    Path("review/review.html").write_text(
        template.replace(
            "PAYLOAD_HERE", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        ),
        encoding="utf-8",
    )
    write_csv(
        "review/assignments.csv",
        [
            dict(
                group=groups[p["page_id"]],
                site_id=p["site_id"],
                page_id=p["page_id"],
                section=p["section_name"],
                rows=p["rows"],
                offers=sum(x["url"] == p["url"] for x in rows),
                url=p["url"],
            )
            for p in pages()
        ],
        ["group", "site_id", "page_id", "section", "rows", "offers", "url"],
    )


if __name__ == "__main__":
    build()
