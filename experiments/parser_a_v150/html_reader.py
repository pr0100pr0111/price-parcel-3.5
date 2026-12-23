import re

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

if __package__:
    from .normalization import clean_text
else:
    from normalization import clean_text


# Границы текстовых блоков и признаки сносок/старых цен.
BLOCKS = "div p li article section main dt dd ul ol table tbody thead tfoot br".split()
FOOTNOTE = re.compile(r"^(?P<marker>\*+|\[\d+\])\s*(?P<body>\S.*)")
NOTE_CLASS = re.compile(r"footnote|price[-_]?note|table[-_]?descr|table[-_]?note", re.I)
OLD_CLASS = re.compile(r"(?:^|[-_])(?:old[-_]?price|price[-_]?old|oldprice)(?:$|[-_])", re.I)
HEADER_NAME = re.compile(r"^(?:услуг[аи]|наименование|вид работ|работ[аы])\b", re.I)


def is_old_price(tag):
    """Зачёркнутую цену оставляем в оригинале, но не считаем действующей."""
    if tag.name in ("s", "strike", "del"):
        return True
    if "line-through" in tag.get("style", "").lower():
        return True
    for class_name in tag.get("class", []):
        if OLD_CLASS.search(class_name):
            return True
    return False


def join_text(parts):
    text = ""
    for part in parts:
        if not part:
            continue
        # Некоторые сайты пишут название и число в отдельных span.
        if text and text[-1].isalpha() and part[0].isdigit():
            text += " "
        text += part
    return text


def text_pair(node):
    """Возвращает два текста: исходный и без зачёркнутых цен."""
    if isinstance(node, Comment):
        return "", ""
    if isinstance(node, NavigableString):
        return str(node), str(node)
    if not isinstance(node, Tag):
        return "", ""
    if node.name == "br":
        return " ", " "

    raw_parts = []
    active_parts = []
    # HTML - дерево. Повторяем ту же функцию для каждого дочернего элемента.
    for child in node.children:
        raw, active = text_pair(child)
        raw_parts.append(raw)
        active_parts.append(active)

    raw = join_text(raw_parts)
    if is_old_price(node):
        return raw, ""
    return raw, join_text(active_parts)


def table_cells(row):
    return row.find_all(["td", "th"], recursive=False)


def all_header_cells(cells):
    for cell in cells:
        if cell.name != "th":
            return False
    return True


def table_text(cells, kind):
    """Формат строки: (тип, исходный текст, список действующих ячеек)."""
    originals = []
    active_cells = []
    for cell in cells:
        raw, active = text_pair(cell)
        originals.append(clean_text(raw))
        active_cells.append(clean_text(active))
    return kind, " | ".join(originals), active_cells


def section_notes(root):
    """Ищем сноски рядом с выбранной таблицей, не во всей странице."""
    scope = root
    while isinstance(scope, Tag) and scope.name not in ("body", "html", "[document]"):
        if scope is not root and len(scope.select("table")) > 2:
            break

        notes = []
        for node in scope.find_all(["p", "div", "small", "td"]):
            in_footer = node.find_parent("tfoot") is not None
            if node.find_parent("tr") and not in_footer:
                continue
            body = clean_text(node.get_text(" ", strip=True))
            classes = " ".join(node.get("class", []))
            marked = node.name == "p" and FOOTNOTE.match(body)
            note_class = NOTE_CLASS.search(classes) and not node.find(["p", "div", "small"])
            if body and (marked or note_class or in_footer) and body not in notes:
                notes.append(body)

        if notes:
            return notes
        scope = scope.parent
    return []


def add_notes(rows, root, explicit_note):
    if explicit_note:
        notes = [explicit_note]
    else:
        notes = section_notes(root)
    for note in notes:
        rows.append(("note", note, [note]))


def selected_rows(soup, locator, explicit_note):
    """Только строки согласованного раздела, указанного в манифесте."""
    if isinstance(locator, str):
        locator = {"root": locator}
    roots = soup.select(locator["root"])
    index = locator.get("index", 0)
    if index < 0 or index >= len(roots):
        raise ValueError("Section locator did not match requested index")
    root = roots[index]
    chosen = root.select(locator.get("rows", "tr"))
    rows = []
    if root.name == "table":
        # Не включаем строки вложенных таблиц.
        own_rows = []
        for node in chosen:
            if node.find_parent("table") is root:
                own_rows.append(node)
        chosen = own_rows

        # Заголовок нужен даже тогда, когда манифест исключает его из среза.
        for tr in root.select("tr"):
            cells = table_cells(tr)
            if not cells:
                continue
            first = clean_text(cells[0].get_text())
            if tr.find_parent("thead") or all_header_cells(cells) or HEADER_NAME.match(first):
                rows.append(table_text(cells, "header"))
                break

    start = locator.get("start", 0)
    end = locator.get("end")
    for node in chosen[start:end]:
        if root.name == "table":
            if node.find_parent("thead") or node.find_parent("tfoot"):
                continue
            cells = table_cells(node)
            if not cells or all_header_cells(cells):
                continue
            if len(cells) == 1 and cells[0].has_attr("colspan"):
                continue
            rows.append(table_text(cells, "row"))
        else:
            # Для карточек собираем видимые фрагменты текста.
            raw = clean_text(node.get_text(" ", strip=True))
            chunks = []
            for fragment in node.strings:
                if isinstance(fragment, Comment):
                    continue
                old = False
                for parent in fragment.parents:
                    if isinstance(parent, Tag) and is_old_price(parent):
                        old = True
                        break
                text = clean_text(str(fragment))
                # Структурная разметка явно обозначает цену, без неё голое число не считается ценой.
                is_price = any(isinstance(parent, Tag) and parent.get("itemprop") == "price"
                               for parent in fragment.parents if parent is not node)
                if is_price and re.fullmatch(r"\d[\d\s]*", text):
                    text += " RUB"
                if not old and text:
                    chunks.append(text)
            rows.append(("block", raw, chunks))

    add_notes(rows, root, explicit_note)
    return rows


def flush_text(rows, buffer):
    """Заканчиваем текущую текстовую строку перед новым блоком HTML."""
    originals = []
    active_parts = []
    for raw, active in buffer:
        originals.append(raw)
        active_parts.append(active)
    raw = clean_text(join_text(originals))
    active = clean_text(join_text(active_parts))
    if raw:
        rows.append(("text", raw, [active]))
    buffer.clear()


def walk_html(node, rows, buffer):
    """Обход дерева HTML для обычного запуска без манифеста."""
    if isinstance(node, Comment):
        return
    if isinstance(node, NavigableString):
        buffer.append((str(node), str(node)))
        return
    if not isinstance(node, Tag):
        return

    if node.name == "tr":
        flush_text(rows, buffer)
        cells = table_cells(node)
        if cells:
            kind = "row"
            if all_header_cells(cells):
                kind = "header"
            rows.append(table_text(cells, kind))
        # В невалидном HTML следующий tr иногда вложен в предыдущий.
        for child in node.children:
            if isinstance(child, Tag) and child.name == "tr":
                walk_html(child, rows, buffer)
        return

    if node.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        flush_text(rows, buffer)
        raw, active = text_pair(node)
        rows.append(("heading", clean_text(raw), [clean_text(active)]))
        return

    if is_old_price(node):
        buffer.append(text_pair(node))
        return

    if node.name in BLOCKS:
        flush_text(rows, buffer)
        if node.name == "table":
            rows.append(("table_boundary", "", []))
        for child in node.children:
            walk_html(child, rows, buffer)
        flush_text(rows, buffer)
        if node.name == "table":
            rows.append(("table_boundary", "", []))
        return

    for child in node.children:
        if isinstance(child, Tag) and (child.name in BLOCKS or child.name == "tr"):
            for inner in node.children:
                walk_html(inner, rows, buffer)
            return

    buffer.append(text_pair(node))


def extract_rows(html, section_selector=None, locator=None, explicit_note=""):
    if isinstance(html, bytes):
        try:
            html = html.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass  # BeautifulSoup самостоятельно определит другую кодировку.
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("head, script, style, template, noscript, [hidden], [aria-hidden=true]"):
        if tag.parent is not None:
            tag.decompose()

    if locator is not None:
        return selected_rows(soup, locator, explicit_note)

    if section_selector:
        roots = soup.select(section_selector)
        if len(roots) != 1:
            raise ValueError("Section selector must match exactly one element")
        root = roots[0]
    else:
        root = soup.body or soup

    rows = []
    buffer = []
    walk_html(root, rows, buffer)
    flush_text(rows, buffer)
    if section_selector:
        add_notes(rows, root, explicit_note)
    return rows
