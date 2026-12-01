"""네이버 증권 외국인 보유율 받는 길 확인(12/2 06:05 대표 "네이버에서 구할 수 있으면 csv로 넣어놓으라고").
옛 표 화면(finance.naver.com/item/frgn.naver)은 바뀌어 표가 없음 → 네이버 증권 모바일 화면이 쓰는 공개 자료 주소 확인."""
import requests

h = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
     "Referer": "https://m.stock.naver.com/"}
for url in ["https://m.stock.naver.com/api/stock/005930/trend?pageSize=5",
            "https://m.stock.naver.com/api/stock/005930/trend?pageSize=60&bizdate=20240105"]:
    try:
        r = requests.get(url, headers=h, timeout=30)
        print(url, r.status_code, len(r.text))
        print(r.text[:1500])
    except Exception as e:  # noqa: BLE001
        print(url, "못 받음", e)
