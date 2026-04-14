from html import escape


_ICONS = {
    "bar-chart": '<path d="M4 20h16"/><path d="M7 16v-6"/><path d="M12 16V4"/><path d="M17 16v-9"/>',
    "book-open": '<path d="M12 7v14"/><path d="M3 18V6a2 2 0 0 1 2-2h7v16H5a2 2 0 0 1-2-2z"/><path d="M12 4h7a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-7"/>',
    "bot": '<path d="M9 3h6"/><path d="M12 3v3"/><rect x="4" y="6" width="16" height="12" rx="4"/><path d="M9 12h.01"/><path d="M15 12h.01"/><path d="M9 16h6"/>',
    "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M3 12h18"/>',
    "bug": '<path d="M10 4h4"/><path d="M12 4v16"/><rect x="7" y="7" width="10" height="10" rx="5"/><path d="M9 10h6"/><path d="M4 13h3"/><path d="M17 13h3"/><path d="M5 8l2 2"/><path d="M19 8l-2 2"/><path d="M5 18l2-2"/><path d="M19 18l-2-2"/>',
    "calendar-days": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="M8 14h.01"/><path d="M12 14h.01"/><path d="M16 14h.01"/><path d="M8 18h.01"/><path d="M12 18h.01"/><path d="M16 18h.01"/>',
    "chart-line": '<path d="M4 19h16"/><path d="m5 15 4-4 3 3 7-8"/>',
    "circle-check": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 5-5"/>',
    "circle-dot": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>',
    "circle-info": '<circle cx="12" cy="12" r="9"/><path d="M12 10v6"/><path d="M12 7h.01"/>',
    "circle-x": '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6"/><path d="m15 9-6 6"/>',
    "clipboard-list": '<rect x="5" y="4" width="14" height="18" rx="2"/><path d="M9 4.5h6"/><path d="M7 9h.01"/><path d="M9 9h6"/><path d="M7 13h.01"/><path d="M9 13h6"/><path d="M7 17h.01"/><path d="M9 17h6"/>',
    "coins": '<ellipse cx="12" cy="5" rx="7" ry="3"/><path d="M5 5v6c0 1.7 3.1 3 7 3s7-1.3 7-3V5"/><path d="M5 11v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    "file-pen": '<path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z"/><path d="M14 2v5h5"/><path d="m10 17 6-6 2 2-6 6-3 1z"/><path d="m15 12 2 2"/>',
    "file-stack": '<path d="M9 4H5a2 2 0 0 0-2 2v12"/><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M12 12h5"/><path d="M12 16h5"/>',
    "file-text": '<path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z"/><path d="M14 2v5h5"/><path d="M9 12h6"/><path d="M9 16h6"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
    "folder-open": '<path d="M3 19 5.3 9.8A2 2 0 0 1 7.2 8H20a1 1 0 0 1 1 1.2L18.7 19a2 2 0 0 1-2 1.5H5a2 2 0 0 1-2-1.5z"/><path d="M5 8V6a2 2 0 0 1 2-2h3l2 2h4"/>',
    "folders": '<path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v1"/><path d="M4 11a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>',
    "heart": '<path d="m12 20-1.8-1.6C5 13.6 2 10.9 2 7.5 2 5 4 3 6.5 3c1.7 0 3.4.8 4.5 2.2C12.1 3.8 13.8 3 15.5 3 18 3 20 5 20 7.5c0 3.4-3 6.1-8.2 10.9L12 20z"/>',
    "key": '<circle cx="7.5" cy="15.5" r="3.5"/><path d="M11 15.5H21"/><path d="M18 12.5v6"/><path d="M15 13.5v4"/>',
    "link": '<path d="M10 13a5 5 0 0 1 0-7l1-1a5 5 0 0 1 7 7l-1 1"/><path d="M14 11a5 5 0 0 1 0 7l-1 1a5 5 0 0 1-7-7l1-1"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "messages-square": '<path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "notebook-text": '<path d="M5 4h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5"/><path d="M9 4v16"/><path d="M13 8h3"/><path d="M13 12h3"/><path d="M13 16h3"/><path d="M4 6h1"/><path d="M4 10h1"/><path d="M4 14h1"/><path d="M4 18h1"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="m20 20-3.5-3.5"/>',
    "sparkles": '<path d="M12 3l1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z"/><path d="m5 14 .6 1.6L7 16l-1.4.5L5 18l-.6-1.5L3 16l1.4-.4L5 14z"/>',
    "table": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18"/><path d="M9 5v14"/><path d="M15 5v14"/>',
    "trash-2": '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    "refresh-cw": '<path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/>',
    "triangle-alert": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h16.9a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "trending-up": '<path d="M4 19h16"/><path d="m5 15 5-5 4 4 5-7"/>',
    "trophy": '<path d="M8 21h8"/><path d="M12 17v4"/><path d="M7 4h10v3a5 5 0 0 1-10 0V4z"/><path d="M5 5H4a2 2 0 0 0 0 4h1"/><path d="M19 5h1a2 2 0 0 1 0 4h-1"/>',
    "zap": '<path d="M13 2 4 14h6l-1 8 9-12h-6z"/>',
}


def icon_svg(
    name: str,
    *,
    size: int = 18,
    color: str = "currentColor",
    stroke_width: float = 1.85,
    cls: str = "",
    style: str = "",
) -> str:
    body = _ICONS[name]
    class_attr = f' class="svg-icon {cls}"' if cls else ' class="svg-icon"'
    style_attr = f' style="color:{color};{style}"' if style or color != "currentColor" else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}"'
        f' viewBox="0 0 24 24" fill="none" stroke="currentColor"'
        f' stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round"'
        f'{class_attr}{style_attr} aria-hidden="true">{body}</svg>'
    )


def icon_text(
    name: str,
    text: str,
    *,
    size: int = 18,
    color: str = "currentColor",
    gap: int = 8,
    cls: str = "icon-inline",
    style: str = "",
    text_is_html: bool = False,
) -> str:
    content = text if text_is_html else escape(text)
    style_attr = f' style="gap:{gap}px;{style}"' if style or gap != 8 else ""
    class_attr = f' class="{cls}"' if cls else ""
    return (
        f"<span{class_attr}{style_attr}>"
        f"{icon_svg(name, size=size, color=color)}"
        f"<span>{content}</span>"
        f"</span>"
    )
