from investgo import get_pair_id, get_historical_prices

for sym in ["VHSCEI", "VHSI", "JNIV", "JNIVE", "Nikkei Volatility"]:
    try:
        pid = get_pair_id([sym], display_mode="first")
        print(sym, "pair_id", pid)
        if pid:
            df = get_historical_prices(str(pid), "01012025", "10082026")
            print("  rows", len(df), "tail", df.tail(2).to_dict())
    except Exception as exc:
        print(sym, "ERR", exc)
