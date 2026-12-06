# region imports
from AlgorithmImports import *
# endregion

class EquityRsiSectorMomentumAlgorithm(QCAlgorithm):
    _tickers = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
    _holdings_count = 3
    _rsi_floor = 50

    def initialize(self) -> None:
        self.set_start_date(2023, 1, 1)
        self.set_end_date(2024, 6, 30)
        self.set_cash(100000)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._rsi_by_symbol = {}
        for ticker in self._tickers:
            equity = self.add_equity(ticker, Resolution.HOUR)
            # Daily RSI on hourly data: the resolution keyword sets the indicator's bar size.
            self._rsi_by_symbol[equity.symbol] = self.rsi(
                equity.symbol, 14, moving_average_type=MovingAverageType.WILDERS, resolution=Resolution.DAILY
            )
        anchor = list(self._rsi_by_symbol)[0]
        self.schedule.on(
            self.date_rules.week_start(anchor),
            self.time_rules.after_market_open(anchor, 30),
            self._rebalance
        )

    def _rebalance(self) -> None:
        readings = {symbol: rsi.current.value for symbol, rsi in self._rsi_by_symbol.items() if rsi.is_ready}
        if not readings:
            return
        ranked = sorted(readings, key=lambda symbol: readings[symbol], reverse=True)
        # Hold the strongest sectors, but only while their RSI shows positive momentum.
        selected = [symbol for symbol in ranked[:self._holdings_count] if readings[symbol] > self._rsi_floor]
        if not selected:
            self.liquidate()
            return
        targets = [PortfolioTarget(symbol, 1 / self._holdings_count) for symbol in selected]
        self.set_holdings(targets, liquidate_existing_holdings=True)
