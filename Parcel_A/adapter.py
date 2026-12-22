if __package__:
    from .parcel import parse_html
else:
    from parcel import parse_html


def parse_section(html, site_id, split, url, section_name, locator,
                  collected_at="", explicit_note=""):
    if not locator:
        raise ValueError("Не задан локатор раздела")
    return parse_html(html, site_id, split, url, section_name,
                      locator=locator, collected_at=collected_at,
                      explicit_note=explicit_note)
