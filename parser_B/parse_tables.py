"""B. Map headings and named DOM components to service, amount and optional conditions."""

import re
from copy import deepcopy
from priceparcel.archive import txt
from priceparcel.offers import offers


def visible(node):
    if not node:
        return ""
    if not node.select_one('s,del,strike,[style*="line-through"],.old-price,.old_price,svg,button'):
        return txt(node)
    copy = deepcopy(node)
    for x in copy.select('s,del,strike,[style*="line-through"],.old-price,.old_price,svg,button'):
        x.decompose()
    return txt(copy)


def header_map(head):
    def col(rx, default=None):
        return next((i for i, h in enumerate(head) if re.search(rx, h, re.I)), default)

    title = col(r"услуг|наименован|вид работ|название", 0)
    price = col("итого|к оплате", col(r"цена|стоимост|тариф|сумма", 1))
    return title, price, col("услови|примечани")


def by_structure(node, container):
    note = ""
    if node.name == "tr":
        h = container.find("tr")
        headers = [txt(x) for x in h.find_all(["td", "th"], recursive=False)] if h else []
        ni, pi, ci = header_map(headers)
        values = [visible(x) for x in node.find_all(["td", "th"], recursive=False)]

        def val(i):
            return values[i] if i is not None and i < len(values) else ""

        name, value, note = val(ni), val(pi), val(ci)
        if not name:
            return
        if name.endswith("*") and "без стоимости запчасти" in txt(container.parent.parent).lower():
            note = "Без стоимости запчасти"
        if (
            "стоимость ремонта указана без учета запчастей" in txt(container.parent).lower()
            and "бесплатно" not in value.lower()
        ):
            note = "Без стоимости запчасти"
    else:
        cells = node.find_all(recursive=False)
        heading = node.select_one(
            'h3,h4,[itemprop="name"],[class*="work-name"] strong,[class*="title"],.table__link'
        )
        price = node.select_one(
            '[data-price-value], [class*="cost"] b, [class*="amount"] b, [class*="price-cost"], [itemprop="price"]'
        )
        name = visible(heading) if heading else (visible(cells[0]) if cells else "")
        if price:
            value = visible(price)
            if node.name == "article" and node.strong and node.span:
                name = txt(node.strong) + " — " + node.span.get_text("|", strip=True).split("|")[0]
                note = "; ".join(txt(t) for t in node.select("small"))
            elif node.select_one('[class*="labor-label"]'):
                note = txt(node.select_one('[class*="labor-label"]'))
            elif "за работу" in txt(price.parent).lower():
                note = "Запчасть отдельно"
        else:
            monetary = [
                visible(c)
                for c in cells[1:]
                if re.search(r"₽|руб|\bр\.|бесплатно|по запросу", txt(c), re.I)
            ]
            value = monetary[0] if monetary else (visible(cells[1]) if len(cells) == 2 else "")
    yield from offers(name, value, note)
