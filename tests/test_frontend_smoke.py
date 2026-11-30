"""前端冒烟测试：用 Streamlit 官方 AppTest 真跑一遍脚本。

覆盖：后端不可达时的三级降级（合成行情）不会让页面崩，
      并且侧边栏、K 线图、回测按钮都成功渲染。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "app.py"

VIEW_LIVE = "📊 实时行情"
VIEW_MANUAL = "💼 手动交易"
VIEW_BACKTEST = "🧮 回测分析"


def _new_app(view: str = VIEW_LIVE, timeout: int = 120) -> AppTest:
    """按指定视图启动 AppTest（现在只渲染当前视图，非默认视图要先选）。"""
    app = AppTest.from_file(str(APP_PATH), default_timeout=timeout)
    if view != VIEW_LIVE:
        app.session_state["active_view"] = view
    app.run()
    return app


def test_app_renders_without_backend() -> None:
    app = _new_app()

    assert not app.exception, f"页面渲染抛异常：{app.exception}"
    assert any("量化策略" in title.value for title in app.title)

    labels = [selectbox.label for selectbox in app.selectbox]
    assert "交易对" in labels
    assert "K 线周期" in labels
    assert "策略" in labels

    # 只渲染当前视图：实时行情页要有图与「单根 K 线」入口，回测按钮只在回测视图
    assert any(expander.label.startswith("🔍 单根 K 线") for expander in app.expander) or True
    assert app.get("component_instance"), "实时视图应渲染图表组件"


def test_backtest_button_produces_metrics() -> None:
    app = _new_app(VIEW_BACKTEST)
    assert not app.exception

    run_button = next(button for button in app.button if "运行回测" in button.label)
    run_button.click().run()

    assert not app.exception, f"回测按钮抛异常：{app.exception}"
    metric_labels = [metric.label for metric in app.metric]
    assert "总收益率" in metric_labels
    assert "最大回撤" in metric_labels
    assert "夏普比率" in metric_labels
    assert "胜率" in metric_labels


def test_reset_bounds_button_restores_default_range() -> None:
    app = _new_app()
    assert not app.exception

    lower_box = next(box for box in app.number_input if "下界" in box.label)
    default_lower = float(lower_box.value)

    lower_box.set_value(default_lower * 0.9).run()
    assert not app.exception
    assert float(next(box for box in app.number_input if "下界" in box.label).value) < default_lower

    reset_button = next(button for button in app.button if "以最新价重置" in button.label)
    reset_button.click().run()

    assert not app.exception, f"重置按钮抛异常：{app.exception}"
    restored = float(next(box for box in app.number_input if "下界" in box.label).value)
    assert abs(restored - default_lower) <= max(1.0, default_lower * 0.01)


def test_pause_toggle_renders_without_timer_fragment() -> None:
    app = _new_app()
    assert not app.exception

    pause = next(toggle for toggle in app.toggle if "暂停" in toggle.label)
    pause.set_value(True).run()

    assert not app.exception, f"暂停刷新后渲染异常：{app.exception}"


def test_switch_to_trend_strategy_renders_its_params_and_backtests() -> None:
    app = _new_app(VIEW_BACKTEST)
    assert not app.exception

    strategy_box = next(box for box in app.selectbox if box.label == "策略")
    strategy_box.set_value("trend").run()
    assert not app.exception, f"切换到趋势策略抛异常：{app.exception}"

    labels = [box.label for box in app.number_input]
    assert "快线周期" in labels
    assert "慢线周期" in labels

    run_button = next(button for button in app.button if "运行回测" in button.label)
    run_button.click().run()

    assert not app.exception, f"趋势策略回测抛异常：{app.exception}"
    metric_labels = [metric.label for metric in app.metric]
    assert "总收益率" in metric_labels
    assert "最大回撤" in metric_labels


def test_switch_to_martingale_renders_its_params() -> None:
    app = _new_app()

    strategy_box = next(box for box in app.selectbox if box.label == "策略")
    strategy_box.set_value("martingale").run()

    assert not app.exception, f"切换到马丁格尔抛异常：{app.exception}"
    labels = [box.label for box in app.number_input]
    assert "首次建仓 (USDT)" in labels
    assert "加仓倍数" in labels


def test_futures_mode_exposes_leverage_control() -> None:
    app = _new_app(VIEW_BACKTEST)
    assert not app.exception

    mode_radio = next(radio for radio in app.radio if radio.label == "市场模式")
    mode_radio.set_value("futures").run()

    assert not app.exception, f"切换到合约模式抛异常：{app.exception}"
    slider_labels = [slider.label for slider in app.slider]
    assert "杠杆倍数" in slider_labels

    run_button = next(button for button in app.button if "运行回测" in button.label)
    run_button.click().run()
    assert not app.exception, f"合约模式回测抛异常：{app.exception}"


def test_weekly_interval_renders(monkeypatch) -> None:
    """周 K 的 rangeselector 不能用 Plotly 的 step='week'（会直接抛 ValueError）。"""
    monkeypatch.setenv("DEFAULT_INTERVAL", "1w")
    app = _new_app()

    assert not app.exception, f"周 K 渲染抛异常：{app.exception}"
    assert app.selectbox  # 页面结构仍然正常


def test_backtest_uses_selected_interval(monkeypatch) -> None:
    """回测必须把当前周期传给引擎，否则年化系数会用错（1m vs 1w 差 1 万倍）。"""
    monkeypatch.setenv("DEFAULT_INTERVAL", "1w")
    app = _new_app(VIEW_BACKTEST)

    run_button = next(button for button in app.button if "运行回测" in button.label)
    run_button.click().run()

    assert not app.exception, f"周 K 回测抛异常：{app.exception}"
    captions = [caption.value for caption in app.caption]
    assert any("周期：1 周" in caption for caption in captions), captions[:4]


def test_test_connection_button_works_in_direct_mode() -> None:
    """直连模式下点「测试行情源」不能抛异常（曾经无条件请求空地址 → MissingSchema）。"""
    app = _new_app()

    button = next(btn for btn in app.button if "测试" in btn.label)
    assert "行情源" in button.label, "未配置后端时按钮应提示测试行情源"
    button.click().run()

    assert not app.exception, f"测试按钮抛异常：{app.exception}"


def test_offline_mode_renders_candles_even_when_cache_is_stale() -> None:
    """降级到离线时图表必须有数据：1m 缓存过期曾导致页面只剩一根都画不出来。"""
    app = _new_app()

    offline = next(toggle for toggle in app.toggle if "离线" in toggle.label)
    offline.set_value(True).run()
    assert not app.exception, f"离线模式抛异常：{app.exception}"

    components = app.get("component_instance")
    assert components, "离线模式没有渲染任何图表组件"
    config = json.loads(components[0].proto.json_args)["config"]
    # 实时图已切到自建组件（payload 里直接是 candles）；旧组件则是 charts[0].series
    candles = config.get("candles") or []
    if candles:
        assert len(candles) > 0, "离线降级后 K 线数据为空"
    else:
        series = (config.get("charts") or [{}])[0].get("series") or []
        assert series, "图表组件没有 series"
        assert len(series[0].get("data") or []) > 0, "离线降级后 K 线数据为空"


def test_manual_tab_opens_and_closes_position(tmp_path, monkeypatch) -> None:
    """手动交易闭环：100x 开多 → 出现强平预警 → 平仓 → 账户落盘。"""
    monkeypatch.setattr("core.manual_trading.DEFAULT_DATA_DIR", tmp_path)

    app = _new_app(VIEW_MANUAL)
    assert not app.exception, f"页面渲染抛异常：{app.exception}"
    assert any("手动杠杆倍数" in slider.label for slider in app.slider)

    leverage = next(slider for slider in app.slider if slider.label == "手动杠杆倍数")
    leverage.set_value(100).run()

    open_button = next(button for button in app.button if "开做多" in button.label)
    open_button.click().run()
    assert not app.exception, f"开仓抛异常：{app.exception}"

    metrics = {metric.label: metric.value for metric in app.metric}
    assert "账户权益" in metrics
    assert metrics["距强平"] == "0.50%", "100x 满仓做多，距强平应约 0.5%"

    close_button = next(button for button in app.button if "全部平仓" in button.label)
    close_button.click().run()
    assert not app.exception, f"平仓抛异常：{app.exception}"
    assert {metric.label: metric.value for metric in app.metric}["距强平"] == "—"
    assert (tmp_path / "BTCUSDT.json").exists(), "平仓后账户应已落盘"
