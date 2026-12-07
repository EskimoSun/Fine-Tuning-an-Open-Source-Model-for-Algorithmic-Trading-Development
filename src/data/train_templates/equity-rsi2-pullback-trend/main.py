# region imports
from AlgorithmImports import *
# endregion

class EquityRsi2PullbackTrendAlgorithm(QCAlgorithm):
    _entry_threshold = 10
    _exit_threshold = 70

    def initialize(self) -> None:
        self.set_start_date(2023, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(100000)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._spy = self.add_equity("SPY", Resolution.DAILY)
        # A 2-period RSI finds short pullbacks; the 200-day SMA keeps trades on the side of the trend.
        # rsi(symbol, period, moving_average_type=..., resolution=...): pass the optional arguments by keyword.
        self._rsi = self.rsi(self._spy, 2, moving_average_type=MovingAverageType.WILDERS, resolution=Resolution.DAILY)
        self._sma = self.sma(self._spy, 200, resolution=Resolution.DAILY)
        self.plot_indicator("RSI", self._rsi)
        self.plot_indicator("Trend", self._sma)

    def on_data(self, data: Slice) -> None:
        if not (self._rsi.is_ready and self._sma.is_ready) or self._spy.symbol not in data.bars:
            return
        rsi = self._rsi.current.value
        price = data.bars[self._spy.symbol].close
        in_uptrend = price > self._sma.current.value
        if not self._spy.invested:
            if in_uptrend and rsi < self._entry_threshold:
                self.set_holdings(self._spy, 1)
        elif rsi > self._exit_threshold or not in_uptrend:
            self.liquidate(self._spy)
