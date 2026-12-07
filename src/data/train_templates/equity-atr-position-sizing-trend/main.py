# region imports
from AlgorithmImports import *
# endregion

class EquityAtrPositionSizingTrendAlgorithm(QCAlgorithm):
    _tickers = ["QQQ", "GLD", "TLT"]
    _risk_per_position = 0.01
    _atr_multiple = 2
    _max_weight = 0.3

    def initialize(self) -> None:
        self.set_start_date(2022, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(100000)
        self.settings.seed_initial_prices = True
        # automatic_indicator_warm_up only supports automatic indicators, not manual indicators.
        self.settings.automatic_indicator_warm_up = True
        self._signals = {}
        for ticker in self._tickers:
            equity = self.add_equity(ticker, Resolution.HOUR)
            # atr(symbol, period, type=..., resolution=...): the smoothing argument is named `type`.
            self._signals[equity.symbol] = (
                self.ema(equity.symbol, 50, resolution=Resolution.DAILY),
                self.ema(equity.symbol, 200, resolution=Resolution.DAILY),
                self.atr(equity.symbol, 20, type=MovingAverageType.WILDERS, resolution=Resolution.DAILY),
            )
        anchor = list(self._signals)[0]
        self.schedule.on(
            self.date_rules.week_start(anchor),
            self.time_rules.after_market_open(anchor, 60),
            self._rebalance
        )

    def _rebalance(self) -> None:
        portfolio_value = self.portfolio.total_portfolio_value
        targets = []
        for symbol, (fast, slow, atr) in self._signals.items():
            if not (fast.is_ready and slow.is_ready and atr.is_ready) or atr.current.value <= 0:
                continue
            price = self.securities[symbol].price
            if price <= 0 or fast.current.value <= slow.current.value:
                continue
            # Size so a move of _atr_multiple ATRs costs _risk_per_position of the portfolio.
            shares = portfolio_value * self._risk_per_position / (self._atr_multiple * atr.current.value)
            weight = min(shares * price / portfolio_value, self._max_weight)
            targets.append(PortfolioTarget(symbol, weight))
        if not targets:
            self.liquidate()
            return
        self.set_holdings(targets, liquidate_existing_holdings=True)
