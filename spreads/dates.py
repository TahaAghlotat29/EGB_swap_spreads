"""Eurex delivery and last trading dates."""
from datetime import date, timedelta


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    wd = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * wd) // 451
    month = (h + wd - 7 * m + 114) // 31
    day = (h + wd - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def eurex_holidays(year: int) -> set[date]:
    e = easter(year)
    return {
        date(year, 1, 1),
        e - timedelta(days=2),
        e + timedelta(days=1),
        date(year, 5, 1),
        date(year, 12, 24),
        date(year, 12, 25),
        date(year, 12, 26),
        date(year, 12, 31),
    }


def is_exchange_day(d: date) -> bool:
    return d.weekday() < 5 and d not in eurex_holidays(d.year)


def delivery_date(year: int, month: int) -> date:
    d = date(year, month, 10)
    while not is_exchange_day(d):
        d += timedelta(days=1)
    return d


def last_trading_date(year: int, month: int) -> date:
    d = delivery_date(year, month)
    exchange_days_back = 0
    while exchange_days_back < 2:
        d -= timedelta(days=1)
        if is_exchange_day(d):
            exchange_days_back += 1
    return d
