# region imports
from AlgorithmImports import *
# endregion

class CryptoBollingerRsiReversalAlgorithm(QCAlgorithm):
    _rsi_oversold = 35
    _max_holding_days = 10

    def initialize(self) -> None:
        self.set_start_date(2023, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(100000)
        self.set_brokerage_model(BrokerageName.COINBASE, AccountType.CASH)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._btc = self.add_crypto("BTCUSD", Resolution.DAILY, Market.COINBASE)
        self._bb = self.bb(
            self._btc, 20, 2, moving_average_type=MovingAverageType.SIMPLE, resolution=Resolution.DAILY
        )
        self._rsi = self.rsi(self._btc, 14, resolution=Resolution.DAILY)
        self._entry_time = None
        self.plot_indicator("Bands", self._bb.upper_band, self._bb.middle_band, self._bb.lower_band)
        self.plot_indicator("RSI", self._rsi)

    def on_data(self, data: Slice) -> None:
        if not (self._bb.is_ready and self._rsi.is_ready) or self._btc.symbol not in data.bars:
            return
        price = data.bars[self._btc.symbol].close
        if not self._btc.invested:
            # Both filters must agree: price below the lower band and RSI oversold.
            if price < self._bb.lower_band.current.value and self._rsi.current.value < self._rsi_oversold:
                # Keep a cash buffer for fees in a cash account.
                self.set_holdings(self._btc, 0.95)
                self._entry_time = self.time
            return
        held_too_long = self._entry_time is not None and self.time - self._entry_time >= timedelta(days=self._max_holding_days)
        if price > self._bb.middle_band.current.value or held_too_long:
            self.liquidate(self._btc)
            self._entry_time = None
