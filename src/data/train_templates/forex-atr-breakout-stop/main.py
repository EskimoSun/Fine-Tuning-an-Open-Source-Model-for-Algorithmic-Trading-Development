# region imports
from AlgorithmImports import *
# endregion

class ForexAtrBreakoutStopAlgorithm(QCAlgorithm):
    _entry_multiple = 1.5
    _stop_multiple = 2.0

    def initialize(self) -> None:
        self.set_start_date(2024, 1, 1)
        self.set_end_date(2024, 6, 30)
        self.set_cash(100000)
        self.set_brokerage_model(BrokerageName.OANDA_BROKERAGE, AccountType.MARGIN)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._pair = self.add_forex("EURUSD", Resolution.HOUR, Market.OANDA)
        self._ema = self.ema(self._pair.symbol, 20, resolution=Resolution.HOUR)
        self._atr = self.atr(self._pair.symbol, 14, resolution=Resolution.HOUR)
        self._stop_price = None
        self.plot_indicator("EMA", self._ema)
        self.plot_indicator("ATR", self._atr)

    def on_data(self, data: Slice) -> None:
        bar = data.quote_bars.get(self._pair.symbol)
        if bar is None or not (self._ema.is_ready and self._atr.is_ready):
            return
        # Wait until the last entry or exit order has filled before acting again.
        if self.transactions.get_open_orders(self._pair.symbol):
            return
        price = bar.close
        atr = self._atr.current.value
        ema = self._ema.current.value
        if not self._pair.invested:
            # Breakout: close more than _entry_multiple ATRs above the EMA.
            if price > ema + self._entry_multiple * atr:
                self.set_holdings(self._pair, 1)
                self._stop_price = price - self._stop_multiple * atr
            return
        # Trail the stop upward only, then exit on the stop or a close back below the EMA.
        trailing_stop = price - self._stop_multiple * atr
        self._stop_price = trailing_stop if self._stop_price is None else max(self._stop_price, trailing_stop)
        if price < self._stop_price or price < ema:
            self.liquidate(self._pair)
            self._stop_price = None
