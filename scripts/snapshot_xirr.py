"""XIRR 计算工具 — 供 sync_snapshots Phase 2 本币/人民币阶段共用

核心 XIRR 算法使用 pyxirr（Rust 后端），鲁棒且高效。
"""

import sys
import os

# 添加 backend 目录到 Python 路径
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend'))

import numpy as np
import pandas as pd

from pyxirr import xirr as xirr_func


def force_xirr(cashflows, dates, tol=1e-10, max_iter=200, initial_guess=None):
    """XIRR 求解器：委托给 pyxirr（Rust 后端）。

    参数类型适配：cashflows 为 list/np.array，dates 为 list/pd.Series。
    tol 和 max_iter 保留仅为向后兼容，pyxirr 内部处理收敛。
    """
    if len(cashflows) < 2 or len(dates) < 2:
        return pd.NA

    # 转换为纯 Python 类型
    cf_list = [float(x) for x in cashflows]
    dt_list = [pd.Timestamp(d).to_pydatetime().date() if hasattr(d, 'to_pydatetime') else d
               for d in dates]

    try:
        result = xirr_func(dt_list, cf_list, guess=initial_guess)
        return result if result is not None else pd.NA
    except Exception:
        return pd.NA


def build_xirr_cashflow_lists(trade_df, group_keys, date_col):
    """为每个分组预计算现金流累积列表，用于 XIRR 逐行二分查找。

    Parameters
    ----------
    trade_df : DataFrame
        已通过 calculate_trade_cashflows 计算好「现金流」列的交易数据。
    group_keys : list
        分组键，如 ['账户', '持有人', '代码', '清仓次数']。
    date_col : str
        日期列名。

    Returns
    -------
    dict
        {g_key: [(截止日期, cashflows_list, dates_list), ...]}
        每个分组按日期升序排列，供二分查找使用。
    """
    lists = {}
    for g_key, g_df in trade_df.groupby(group_keys):
        g_df_merge = g_df.groupby(date_col)['现金流'].sum().reset_index()
        g_df_merge = g_df_merge[g_df_merge['现金流'] != 0].sort_values(by=date_col).reset_index(drop=True)
        cum_lists = []
        cum_cf = []
        cum_dt = []
        for _, t_row in g_df_merge.iterrows():
            cum_cf.append(t_row['现金流'])
            cum_dt.append(t_row[date_col])
            cum_lists.append((t_row[date_col], cum_cf.copy(), cum_dt.copy()))
        lists[g_key] = cum_lists
    return lists


def make_xirr_calculator(group_keys, date_col, end_cash_col, xirr_lists):
    """返回可用于 ``df.apply(axis=1)`` 的 XIRR 计算函数。

    每次调用使用二分查找定位截止日期的累积现金流，附加当前持仓价值后求解 XIRR。
    同组内缓存上次求解结果作为下一行的牛顿法初始猜测。

    Parameters
    ----------
    group_keys : list
        分组键。
    date_col : str
        日期列名。
    end_cash_col : str
        期末现金/金额列名（如 '计算金额(本币)' 或 '计算金额(人民币)'）。
    xirr_lists : dict
        build_xirr_cashflow_lists 的返回值。

    Returns
    -------
    callable
        ``(row: Series) -> float | pd.NA``
    """
    cache = {}

    def calc(row):
        g_key = (row['账户'], row['持有人'], row['代码'], row['清仓次数'])
        curr_date = pd.Timestamp(row[date_col]).normalize()
        curr_end_cash = row[end_cash_col]

        if g_key not in xirr_lists:
            return pd.NA

        g_lists = xirr_lists[g_key]
        if not g_lists:
            return pd.NA

        # 二分查找最后一个 <= curr_date 的累积现金流
        cashflows = None
        dates_xirr = None
        lo, hi = 0, len(g_lists) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if g_lists[mid][0] <= curr_date:
                cashflows = g_lists[mid][1]
                dates_xirr = g_lists[mid][2]
                lo = mid + 1
            else:
                hi = mid - 1

        if cashflows is None or len(cashflows) < 1:
            return pd.NA

        cashflows = cashflows.copy()
        dates_xirr = dates_xirr.copy()

        if pd.notna(curr_end_cash):
            cashflows.append(float(curr_end_cash))
            dates_xirr.append(curr_date)
            if len(dates_xirr) >= 2 and dates_xirr[-1] == dates_xirr[-2]:
                cashflows[-2] = cashflows[-2] + cashflows[-1]
                cashflows.pop(-1)
                dates_xirr.pop(-1)

        if len(cashflows) < 2:
            return pd.NA

        try:
            initial = cache.get(g_key)
            xirr_rate = force_xirr(cashflows, dates_xirr, initial_guess=initial)
            if pd.notna(xirr_rate) and -0.99 < xirr_rate < 10:
                cache[g_key] = xirr_rate
                return round(xirr_rate, 4)
            return pd.NA
        except Exception as e:
            print(f"XIRR异常：日期={dates_xirr} 现金流={cashflows} 异常={e}")
            return pd.NA

    return calc
