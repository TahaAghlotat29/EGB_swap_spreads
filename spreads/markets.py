"""Countries, tenors and Eurex German futures."""

COUNTRIES = {"DE": "Germany", "FR": "France", "IT": "Italy", "ES": "Spain"}
TENORS = (2, 5, 10, 30)

SWAP_TENORS = (2, 3, 4, 5, 8, 10, 12, 25, 30)

FUTURES = {
    "FGBS": {"name": "Schatz", "notional_coupon": 6.0, "cash": 2, "window": (1.75, 2.25)},
    "FGBM": {"name": "Bobl", "notional_coupon": 6.0, "cash": 5, "window": (4.5, 5.5)},
    "FGBL": {"name": "Bund", "notional_coupon": 6.0, "cash": 10, "window": (8.5, 10.5)},
    "FGBX": {"name": "Buxl", "notional_coupon": 4.0, "cash": 30, "window": (24.0, 35.0)},
}
DELIVERY_MONTHS = (3, 6, 9, 12)
CONTRACT_SIZE = 100_000
