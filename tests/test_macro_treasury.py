import httpx
from ingest.macro_treasury import fetch_treasury_tenor

CSV = "Date,1 Mo,2 Mo,3 Mo,2 Yr,10 Yr\n01/02/2026,3.7,3.6,3.65,3.47,4.19\n"


def test_treasury_parses_10y():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=CSV)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        df = fetch_treasury_tenor("DGS10", years=[2026], real=False, client=client)
    assert float(df.iloc[0]["value"]) == 4.19
    assert df.iloc[0]["source"] == "treasury"
