import os
import json
import time
import datetime
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from google import genai
from google.genai import types

# 1. 設定・ポイントテーブル（関東追加）
TARGET_URLS = [
    {"url": "https://kyudo.jp", "default_scale": "national"},
    {"url": "https://ibaraki-kyudo.jp", "default_scale": "prefectural"},
    {"url": "https://tochigi-kyudo.com", "default_scale": "prefectural"},
    {"url": "https://gunma-kyudo.jp", "default_scale": "prefectural"},
    {"url": "https://saikyuren.jp", "default_scale": "prefectural"},
    {"url": "http://kyudo-chiba.jp", "default_scale": "prefectural"},
    {"url": "https://kyudo.tokyo", "default_scale": "prefectural"},
    {"url": "https://yamanashi-kyudo.jp", "default_scale": "prefectural"},
]

POINTS_NATIONAL = {1: 200, 2: 140, 3: 100, 4: 80, 5: 60, 6: 50, 7: 40, 8: 30, 9: 20, 10: 10}
POINTS_PREFECTURAL = {1: 100, 2: 70, 3: 50, 4: 40, 5: 30, 6: 25, 7: 20, 8: 15, 9: 10, 10: 5}

HISTORY_FILE = "results_history.json"
RANKING_FILE = "ranking.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# 2. PDF収集・テキスト抽出（今年分フィルター付き）
def is_old_year_pdf(label, url, current_year):
    """過去年度のPDFならTrueを返してスキップする"""
    target = f"{label} {url}".lower()
    reiwa = current_year - 2018  # 2026年 -> 令和8年import os
import json
import time
import datetime
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from google import genai
from google.genai import types

# 1. 設定・ポイントテーブル（確認済みの関東公式URL）
TARGET_URLS = [
    {"url": "https://kyudo.jp", "default_scale": "national"},
    {"url": "http://www.kyudo-ibaraki.jp/", "default_scale": "prefectural"},     # 茨城県弓道連盟
    {"url": "https://www.kyudo-tochigi.jp/", "default_scale": "prefectural"},    # 栃木県弓道連盟
    {"url": "https://gunkyuren.com/", "default_scale": "prefectural"},           # 群馬県弓道連盟
    {"url": "https://www.saikyuren.jp/", "default_scale": "prefectural"},        # 埼玉県弓道連盟
    {"url": "http://kyudo-chiba.jp/", "default_scale": "prefectural"},           # 千葉県弓道連盟
    {"url": "https://kyudo.tokyo", "default_scale": "prefectural"},             # 東京都弓道連盟
    {"url": "http://kyudo-yamanashi.com/", "default_scale": "prefectural"},      # 山梨県弓道連盟
]

POINTS_NATIONAL = {1: 200, 2: 140, 3: 100, 4: 80, 5: 60, 6: 50, 7: 40, 8: 30, 9: 20, 10: 10}
POINTS_PREFECTURAL = {1: 100, 2: 70, 3: 50, 4: 40, 5: 30, 6: 25, 7: 20, 8: 15, 9: 10, 10: 5}

HISTORY_FILE = "results_history.json"
RANKING_FILE = "ranking.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# 2. PDF収集・テキスト抽出（2020年〜前年までの古いPDFをすべてスキップ）
def is_current_year_pdf(label, url, current_year):
    """今年の西暦または和暦が含まれている場合のみTrueを返す（それ以外はすべてスキップ）"""
    target = f"{label} {url}".lower()
    # 全角数字を半角に変換して判定しやすくする
    target = target.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    reiwa = current_year - 2018  # 2026年 -> 8
    valid_keywords = [
        str(current_year),      # 2026
        f"令和{reiwa}",          # 令和8
        f"r{reiwa}",            # r8
        f"r0{reiwa}",           # r08
    ]
    return any(k in target for k in valid_keywords)

def get_link_label(a_tag):
    text = a_tag.get_text(strip=True)
    alts = " ".join(img.get("alt", "") for img in a_tag.find_all("img"))
    return f"{text} {alts}".strip()

def find_result_pdfs(base_url):
    pdf_urls = set()
    keywords = ["結果", "成績", "入賞", "記録"]
    exclude_words = ["審査", "chuoshinsa", "shinsa", "要項", "申込", "日程", "予定", "過去", "歴代"]
    jst = datetime.timezone(datetime.timedelta(hours=9))
    current_year = datetime.datetime.now(jst).year
    visited_pages = 0
    MAX_SUB_PAGES = 10

    try:
        res = requests.get(base_url, headers=HEADERS, timeout=8)
        res.encoding = res.apparent_encoding
        soup = BeautifulSoup(res.text, "html.parser")
        for a in soup.find_all("a", href=True):
            label = get_link_label(a)
            full_url = requests.compat.urljoin(base_url, a["href"])

            if any(ex in label or ex in full_url.lower() for ex in exclude_words):
                continue

            if any(kw in label for kw in keywords):
                # 直接PDFリンクの場合は「今年」の表記があるものだけ取得
                if full_url.lower().endswith(".pdf"):
                    if is_current_year_pdf(label, full_url, current_year):
                        pdf_urls.add(full_url)
                # 詳細ページ（HTML）を1階層だけたどる
                elif full_url.startswith("http") and full_url != base_url and visited_pages < MAX_SUB_PAGES:
                    visited_pages += 1
                    try:
                        sub_res = requests.get(full_url, headers=HEADERS, timeout=8)
                        sub_res.encoding = sub_res.apparent_encoding
                        sub_soup = BeautifulSoup(sub_res.text, "html.parser")
                        for sub_a in sub_soup.find_all("a", href=True):
                            sub_url = requests.compat.urljoin(full_url, sub_a["href"])
                            sub_label = get_link_label(sub_a)
                            if any(ex in sub_label or ex in sub_url.lower() for ex in exclude_words):
                                continue
                            if sub_url.lower().endswith(".pdf") and (
                                any(kw in sub_label for kw in keywords) or "result" in sub_url.lower()
                            ):
                                # 親リンクまたは子リンクに「今年」の表記があるPDFだけ取得
                                if is_current_year_pdf(f"{label} {sub_label}", sub_url, current_year):
                                    pdf_urls.add(sub_url)
                    except Exception:
                        pass
    except Exception as e:
        print(f"一覧取得エラー ({base_url}): {e}")
    return list(pdf_urls)

def extract_text_from_pdf(pdf_url):
    temp_pdf = "temp_result.pdf"
    try:
        res = requests.get(pdf_url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        with open(temp_pdf, "wb") as f:
            f.write(res.content)
        reader = PdfReader(temp_pdf)
        text = "".join([page.extract_text() or "" for page in reader.pages])
        return text[:15000]
    except Exception as e:
        print(f"PDF読み込みエラー ({pdf_url}): {e}")
        return ""
    finally:
        if os.path.exists(temp_pdf):
            os.remove(temp_pdf)

# ==========================================
# 3. Gemini APIによる入賞者・大会情報の構造化
# ==========================================
def parse_results_with_gemini(client, pdf_text, pdf_url, default_scale):
    """PDFテキストから大会情報（日時・場所・大会名）と入賞者（1〜10位）を抽出する（リトライ機能付き）"""
    prompt = f"""
あなたは弓道大会の結果データを整理するアシスタントです。
以下のテキストは弓道大会の「結果PDF」から抽出したものです。
大会の基本情報（日時・場所・大会名）と、個人の部の入賞者情報（1位〜10位まで）を抽出し、JSON形式で出力してください。

【抽出ルール】
- 団体戦の結果は除外し、「個人戦（男子の部・女子の部・一般の部など）」のみ抽出してください。
- 男女や部門が分かれている場合は、それぞれの部門ごとに1位〜10位を抽出してください。
- 4位以下が記載されていない場合は、記載されている順位（1〜3位など）のみ抽出してください。
- 同順位が複数名いる場合は、全員に同じ順位（rank）を割り当ててください。
- 選手名（player_name）はスペースを詰めて正規化してください（例: "山田 太郎" -> "山田太郎"）。
- 大会場所（location）は会場名や都道府県名を記載してください（不明な場合は「記載なし」）。
- 大会規模（scale）は、全日本選手権・明治神宮奉納・国スポ・全国選抜などの全国規模なら "national"、それ以外の地方・都道府県大会なら "{default_scale}" としてください。
- 開催年（year）は西暦4桁の整数で出力してください（和暦の場合は西暦に変換。例: 令和8年 -> 2026）。
- 結果PDFではない場合や個人戦の結果がない場合は、results を空配列 [] にしてください。

【出力JSONフォーマット】
{{
  "tournament_name": "大会名",
  "year": 2026,
  "date": "YYYY-MM-DD（不明な場合はYYYY-01-01）",
  "date_display": "表示用の開催日（例: 2026年11月4日）",
  "location": "大会場所（会場名・都道府県）",
  "scale": "national または prefectural",
  "results": [
    {{
      "division": "男子の部（不明な場合は一般）",
      "rank": 1,
      "player_name": "選手名",
      "affiliation": "所属（都道府県や支部名、不明な場合は空文字）"
    }}
  ]
}}

【抽出対象のテキスト】
{pdf_text}
"""
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"]

    for attempt, model_name in enumerate(models_to_try, start=1):
        try:
            print(f"    AI解析中... モデル: {model_name} (試行 {attempt}/{len(models_to_try)})")
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads(response.text)
            data["url"] = pdf_url
            return data
        except Exception as e:
            print(f"    AI解析エラー (試行 {attempt}): {e}")
            if attempt < len(models_to_try):
                time.sleep(5)

    return None

# ==========================================
# 4. ポイント計算・年間ベスト5集計・対象大会一覧作成
# ==========================================
def calculate_rankings_and_tournaments(history_data, target_year):
    """履歴データから指定年のベスト5ランキングと、集計対象大会の一覧を作成する"""
    player_records = {}
    counted_tournaments = []

    for item in history_data.values():
        if item.get("year") != target_year:
            continue

        results = item.get("results", [])
        if not results:
            continue

        scale = item.get("scale", "prefectural")
        point_table = POINTS_NATIONAL if scale == "national" else POINTS_PREFECTURAL
        t_name = item.get("tournament_name", "不明な大会")
        t_date = item.get("date", "")
        t_date_disp = item.get("date_display", t_date)
        t_location = item.get("location", "記載なし")
        t_url = item.get("url", "")

        counted_tournaments.append({
            "date": t_date,
            "date_display": t_date_disp,
            "location": t_location,
            "tournament_name": t_name,
            "scale": "全国" if scale == "national" else "都道府県",
            "url": t_url
        })

        for res in results:
            rank = res.get("rank")
            name = res.get("player_name", "").strip()
            aff = res.get("affiliation", "").strip()
            div = res.get("division", "")

            if not name or rank not in point_table:
                continue

            pts = point_table[rank]
            player_key = f"{name}_{aff}" if aff else name

            if player_key not in player_records:
                player_records[player_key] = {
                    "player_name": name,
                    "affiliation": aff if aff else "所属不明",
                    "division_hint": div,
                    "records": []
                }

            player_records[player_key]["records"].append({
                "tournament_name": t_name,
                "date": t_date,
                "division": div,
                "rank": rank,
                "points": pts
            })

    ranking_list = []
    for p_data in player_records.values():
        sorted_recs = sorted(p_data["records"], key=lambda x: x["points"], reverse=True)
        best5 = sorted_recs[:5]
        total_points = sum(r["points"] for r in best5)

        ranking_list.append({
            "player_name": p_data["player_name"],
            "affiliation": p_data["affiliation"],
            "total_points": total_points,
            "counted_tournaments": len(best5),
            "best5_details": best5
        })

    ranking_list.sort(key=lambda x: x["total_points"], reverse=True)
    for idx, entry in enumerate(ranking_list, start=1):
        entry["ranking"] = idx

    counted_tournaments.sort(key=lambda x: x["date"])

    return ranking_list, counted_tournaments

# ==========================================
# 5. メイン処理
# ==========================================
def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY が設定されていません。")
    client = genai.Client(api_key=api_key)

    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history_data = json.load(f)
    else:
        history_data = {}

    for site in TARGET_URLS:
        base_url = site["url"]
        default_scale = site["default_scale"]
        print(f"結果PDFを探索中: {base_url}")
        pdf_urls = find_result_pdfs(base_url)

        for pdf_url in pdf_urls:
            if pdf_url in history_data:
                continue

            print(f"  新規結果PDFを解析中: {pdf_url}")
            pdf_text = extract_text_from_pdf(pdf_url)
            if pdf_text.strip():
                parsed = parse_results_with_gemini(client, pdf_text, pdf_url, default_scale)
                if parsed:
                    history_data[pdf_url] = parsed
            time.sleep(1.0)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history_data, f, ensure_ascii=False, indent=2)

    jst = datetime.timezone(datetime.timedelta(hours=9))
    now_jst = datetime.datetime.now(jst)
    current_year = now_jst.year

    ranking_list, counted_tournaments = calculate_rankings_and_tournaments(history_data, current_year)
    output_ranking = {
        "updated_at": now_jst.strftime("%Y-%m-%d %H:%M"),
        "target_year": current_year,
        "ranking": ranking_list
    }

    with open(RANKING_FILE, "w", encoding="utf-8") as f:
        json.dump(output_ranking, f, ensure_ascii=False, indent=2)

    print(f"完了: {current_year}年の選手ランキング（{len(ranking_list)}名）を {RANKING_FILE} に保存しました。")

if __name__ == "__main__":
    main()
