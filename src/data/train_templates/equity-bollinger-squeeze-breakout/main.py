# region imports
from AlgorithmImports import *
# endregion

class EquityBollingerSqueezeBreakoutAlgorithm(QCAlgorithm):
    _squeeze_lookback = 60

    def initialize(self) -> None:
        self.set_start_date(2022, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(100000)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._iwm = self.add_equity("IWM", Resolution.DAILY)
        # bb(symbol, period, k, moving_average_type=..., resolution=...): pass the optional arguments by keyword.
        self._bb = self.bb(self._iwm, 20, 2, resolution=Resolution.DAILY)
        # Recent band widths; a new low in width marks a volatility squeeze.
        self._band_widths = RollingWindow[float](self._squeeze_lookback)
        self._squeeze_armed = False
        self.plot_indicator("Bands", self._bb.upper_band, self._bb.middle_band, self._bb.lower_band)
        self.plot_indicator("Band Width", self._bb.band_width)

    def on_data(self, data: Slice) -> None:
        if not self._bb.is_ready or self._iwm.symbol not in data.bars:
            return
        width = self._bb.band_width.current.value
        if self._band_widths.is_ready and width <= min(self._band_widths):
            self._squeeze_armed = True
        self._band_widths.add(width)

        price = data.bars[self._iwm.symbol].close
        if not self._iwm.invested:
            if self._squeeze_armed and price > self._bb.upper_band.current.value:
                self.set_holdings(self._iwm, 1)
                self._squeeze_armed = False
        elif price < self._bb.middle_band.current.value:
            self.liquidate(self._iwm)
