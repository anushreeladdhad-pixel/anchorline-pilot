from types import SimpleNamespace

import pytest

from app.config import ALPACA_PAPER_BASE_URL
from execution.alpaca_client import Broker, NotPaperAccountError


class FakeClient:
    def __init__(self, base=ALPACA_PAPER_BASE_URL, number="PA123", margin="2", no_shorting=False):
        self._base_url = base
        self.number = number
        self.cfg = SimpleNamespace(max_margin_multiplier=margin, no_shorting=no_shorting)
        self.cfg.model_copy = lambda update: SimpleNamespace(**{**self.cfg.__dict__, **update, "model_copy": self.cfg.model_copy})
        self.set_calls = 0

    def get_account(self):
        return SimpleNamespace(account_number=self.number, equity="100000", cash="100000")

    def get_account_configurations(self):
        return self.cfg

    def set_account_configurations(self, cfg):
        self.set_calls += 1
        self.cfg = cfg
        return cfg


def test_paper_account_passes():
    assert Broker("k", "s", FakeClient()).assert_paper().account_number == "PA123"


def test_live_url_is_refused():
    with pytest.raises(NotPaperAccountError):
        Broker("k", "s", FakeClient(base="https://api.alpaca.markets")).assert_paper()


def test_non_paper_account_number_is_refused():
    with pytest.raises(NotPaperAccountError):
        Broker("k", "s", FakeClient(number="123456789")).assert_paper()


def test_default_client_is_paper_url():
    b = Broker("k", "s")
    raw = b.client._base_url
    assert str(getattr(raw, "value", raw)).rstrip("/") == ALPACA_PAPER_BASE_URL
    b.assert_paper.__self__  # constructed without network


def test_configure_sets_no_margin_and_no_shorting():
    fake = FakeClient()
    cfg = Broker("k", "s", fake).configure_account()
    assert cfg.max_margin_multiplier == "1" and cfg.no_shorting is True
    assert fake.set_calls == 1


def test_configure_is_noop_when_already_correct():
    fake = FakeClient(margin="1", no_shorting=True)
    Broker("k", "s", fake).configure_account()
    assert fake.set_calls == 0


def test_missing_keys_rejected():
    with pytest.raises(ValueError):
        Broker("", "")
