`parseBRL("12.500,00")` in src/money.js returns NaN, because of the thousands separator. Fix it so it returns 1250000.
