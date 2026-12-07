"""rendercv 2.8 design that implements the master CV's [CV-FORMAT-STANDARD]:
A4; margins ~ top 620 / bottom 600 / left-right 850 DXA; Arial; name 18pt bold, headline 11.5pt bold, section headings 11pt
bold caps with a thin rule, body 10pt, contact 9.5pt; black only; no icons, photo, header/footer content; pipes as
separators (no middle dots); justified body; dates right-aligned on the job line."""

BLACK = "rgb(0, 0, 0)"

DESIGN = {
    "theme": "classic",
    "page": {"size": "a4", "top_margin": "1.09cm", "bottom_margin": "1.06cm", "left_margin": "1.5cm", "right_margin": "1.5cm",
             "show_footer": False, "show_top_note": False},
    "colors": {k: BLACK for k in ("body", "name", "headline", "connections", "section_titles", "links", "footer", "top_note")},
    "typography": {
        "line_spacing": "0.5em", "alignment": "justified", "date_and_location_column_alignment": "right",
        "font_family": {k: "Arial" for k in ("body", "name", "headline", "connections", "section_titles")},
        "font_size": {"body": "10pt", "name": "18pt", "headline": "11.5pt", "connections": "9.5pt", "section_titles": "11pt"},
        "small_caps": {"name": False, "headline": False, "connections": False, "section_titles": False},
        "bold": {"name": True, "headline": True, "connections": False, "section_titles": True},
    },
    "links": {"underline": False, "show_external_link_icon": False},
    "header": {"alignment": "left", "space_below_name": "0.2cm", "space_below_headline": "0.2cm", "space_below_connections": "0.3cm",
               "connections": {"phone_number_format": "international", "hyperlink": False, "show_icons": False,
                               "display_urls_instead_of_usernames": True, "separator": "|", "space_between_connections": "0.25cm"}},
    "section_titles": {"type": "with_full_line", "line_thickness": "0.5pt", "space_above": "0.35cm", "space_below": "0.15cm"},
    "sections": {"allow_page_break": True, "space_between_regular_entries": "0.7em", "space_between_text_based_entries": "0.25em",
                 "show_time_spans_in": []},
    "entries": {"date_and_location_width": "4.2cm", "allow_page_break": False, "short_second_row": False,
                "highlights": {"bullet": "•", "space_left": "0.15cm", "space_between_items": "0.05cm"}},
    "templates": {
        "experience_entry": {"main_column": "**POSITION** | COMPANY\nSUMMARY\nHIGHLIGHTS", "date_and_location_column": "LOCATION\nDATE"},
        "date_range": "START_DATE – END_DATE",
    },
}

LOCALES = {
    "en": {"language": "english"},
    "fr": {"language": "french"},
}

RENDER_SETTINGS = {"current_date": "today", "bold_keywords": [],
                   "render_command": {"dont_generate_markdown": True, "dont_generate_html": True, "dont_generate_png": True}}
