import json
import os
import re
from datetime import datetime, timezone, timedelta
import requests
import yfinance as yf
import feedparser

KST = timezone(timedelta(hours=9))
NOW_KST = datetime.now(KST).strftime("%Y.%m.%d %H:%M KST")

def get_yf_quote(ticker):
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period="5d")
        if len(hist) < 2:
            return None, None
        close = float(hist["Close"].iloc[-1])
        prev = float(hist["Close"].iloc[-2])
        chg_pct = ((close - prev) / prev) * 100
        return round(close, 2), round(chg_pct, 2)
    except Exception:
        return None, None

def get_fear_greed():
    url = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://edition.cnn.com/",
        "Origin": "https://edition.cnn.com",
    }
    rating_map = {
        "extreme fear": "극단적 공포",
        "fear": "공포",
        "neutral": "중립",
        "greed": "탐욕",
        "extreme greed": "극단적 탐욕",
    }
    try:
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
        score = round(data["fear_and_greed"]["score"])
        raw_rating = str(data["fear_and_greed"]["rating"]).lower()
        rating = rating_map.get(raw_rating, raw_rating)
        return score, rating
    except Exception as e:
        print(f"Fear & Greed fetch failed: {e}")
        return None, "확인 불가"

def get_news_headlines():
    feeds = [
        "https://feeds.content.dowjones.io/public/rss/mw_topstories",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"
    ]
    headlines = []
    for url in feeds:
        try:
            d = feedparser.parse(url)
            for entry in d.entries[:4]:
                headlines.append(entry.title)
        except Exception:
            continue
    return headlines[:6]

def call_gemini(metrics, headlines):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise ValueError("GEMINI_API_KEY가 설정되지 않았습니다.")

    prompt = f"""
현재 시각: {NOW_KST}
수집된 시장 지표: {json.dumps(metrics, ensure_ascii=False)}
최신 영문 뉴스 헤드라인: {json.dumps(headlines, ensure_ascii=False)}

위 데이터를 바탕으로 한국어 JSON만 출력해. 마크다운 코드블록 없이 순수 JSON만 반환해.
규칙:
1. summary: 등락 나열 금지. 지금 시장의 핵심 원인과 반대 요인을 판단해 1문장 '니다체'로 작성.
2. mood: 유동성, 금리, 신용 스프레드, 유가 4개 항목을 각각 "도움 쪽", "보통", "부담 쪽" 중 하나로 판단.
3. next_event: 다가오는 주요 거시 일정(FOMC, CPI, 고용지표, 대형 실적 등) 1줄 (날짜 포함).
4. top_news: 가장 중요한 뉴스 1줄 (한국어 번역/요약).
5. must_know_news: 앱 내부용 꼭 알아둘 뉴스 3개 (배열, 각 1줄 한국어).
6. asset_strength: 주식, 채권, 달러, 원자재, 암호화폐의 상대 강약 (배열: [{{"name":"...", "status":"강세/보합/약세", "note":"짧은 이유"}}]).
7. check_today: 오늘 확인할 것 3개 (배열, 각 1줄).

출력 JSON 형식:
{{
  "summary": "...",
  "mood": {{
    "유동성": "보통",
    "금리": "부담 쪽",
    "신용 스프레드": "도움 쪽",
    "유가": "도움 쪽"
  }},
  "next_event": "...",
  "top_news": "...",
  "must_know_news": ["...", "...", "..."],
  "asset_strength": [
    {{"name": "미국 주식", "status": "강세", "note": "..."}}
  ],
  "check_today": ["...", "...", "..."]
}}
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    res = requests.post(url, json=payload, timeout=30)
    res.raise_for_status()
    text = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    text = re.sub(r"^```json\s*|\s*```$", "", text.strip())
    return json.loads(text)

def main():
    sp500, sp500_chg = get_yf_quote("^GSPC")
    nasdaq, nasdaq_chg = get_yf_quote("^IXIC")
    kospi, kospi_chg = get_yf_quote("^KS11")
    usdkrw, usdkrw_chg = get_yf_quote("KRW=X")
    us10y, us10y_chg = get_yf_quote("^TNX")
    btc, btc_chg = get_yf_quote("BTC-USD")
    wti, wti_chg = get_yf_quote("CL=F")
    gold, gold_chg = get_yf_quote("GC=F")
    vix, _ = get_yf_quote("^VIX")
    fg_score, fg_rating = get_fear_greed()
    headlines = get_news_headlines()

    metrics = {
        "sp500": {"value": sp500, "chg": sp500_chg},
        "fear_greed": {"value": fg_score, "rating": fg_rating},
        "usdkrw": {"value": usdkrw, "chg": usdkrw_chg},
        "us10y": {"value": us10y, "chg": us10y_chg},
        "kospi": {"value": kospi, "chg": kospi_chg},
        "btc": {"value": btc, "chg": btc_chg},
        "nasdaq": {"value": nasdaq, "chg": nasdaq_chg},
        "wti": {"value": wti, "chg": wti_chg},
        "gold": {"value": gold, "chg": gold_chg},
        "vix": vix
    }

    ai_data = call_gemini(metrics, headlines)

    output = {
        "updated_at": NOW_KST,
        "metrics": metrics,
        **ai_data
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
