"""Нормализация строк INI — как good_string / good_list_string в main.py."""


def good_string(string: str) -> str:
    """Приводит строку INI к стандартному виду (без табов, двойных пробелов и комментариев)."""
    while "\t" in string:
        string = string.replace("\t", " ")
    while "  " in string:
        string = string.replace("  ", " ")
    comment_pos = string.find(";")
    if comment_pos != -1:
        string = string[:comment_pos]
    return string.strip()


def good_list_string(lines) -> list[str]:
    return [good_string(line) for line in lines]
