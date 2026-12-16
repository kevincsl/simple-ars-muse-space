"""Fixed UI strings in en / zh-TW / bilingual (design-plan §10.6). Traditional Chinese (Taiwan) only."""

from __future__ import annotations

# key: (English, 繁體中文)
STRINGS: dict[str, tuple[str, str]] = {
    # audience
    "waiting": ("Waiting for the presenter to open voting", "等待講者開放投票"),
    "voted": ("Vote received. Thank you.", "已收到你的投票，謝謝"),
    "closed": ("Voting is closed.", "投票已結束"),
    "not_current": ("This question is not open right now.", "這個題目目前沒有開放"),
    "send_vote": ("Send vote", "送出投票"),
    "send": ("Send", "送出"),
    "select_all": ("Select all that apply", "可複選"),
    "sent_n": ("Sent {n}. You can send another.", "已送出 {n} 則，可以再送"),
    "sent_1": ("Sent 1. You can send another.", "已送出 1 則，可以再送"),
    "reading_rule": ("Reading time: {r} seconds", "閱讀時間 {r} 秒"),
    "send_failed": ("Couldn't send — try again", "無法送出，請再試一次"),
    "round_changed": ("This round has changed", "這一輪已經更新"),
    "cookies_needed": ("Please allow cookies in this browser to vote.", "請允許這個瀏覽器使用 Cookie 才能投票"),
    "unknown_question": ("This question link is not valid.", "這個題目連結無效"),
    "enter_code": ("Enter the 4-digit code", "輸入 4 位數代碼"),
    "unknown_code": ("That code is not right. Check the screen.", "代碼不對，請看投影畫面上的代碼"),
    "no_current": ("No question is open yet.", "目前還沒有題目"),
    "guest_n": ("Audience {n}", "聽眾 {n}"),
    "text_placeholder": ("Type your answer", "輸入你的回答"),
    "reconnecting": ("Reconnecting…", "重新連線中…"),
    "sending_retry": ("Connection is slow. Your answer will be sent automatically.", "連線不穩，回答會自動送出"),
    "your_name": ("Your name", "你的名字"),
    "join_btn": ("Join", "加入"),
    "save_name": ("Save", "儲存"),
    "name_shown": ("Your name will be shown on the screen.", "你的名字會顯示在投影畫面上"),
    "time_left_s": ("{t} s left", "還剩 {t} 秒"),
    "time_left_m": ("{t} left", "還剩 {t}"),
    "time_limit_short": ("Time limit: {n} seconds", "限時 {n} 秒"),
    "quick_fire_rule": ("Quick-fire: {r} s to read, {a} s to answer", "快問快答：閱讀 {r} 秒，作答 {a} 秒"),
    "speed_round_rule": ("Speed round: {a} s to answer", "搶答：作答 {a} 秒"),
    "reading_in": ("Voting starts in {t} s", "{t} 秒後開始作答"),
    "you_are": ("You: {name}", "你：{name}"),
    "change": ("change", "修改"),
    "choose_another": ("Please choose another name", "請換一個名字"),
    "name_first": ("Enter your name to answer", "請先輸入名字再作答"),
    "you_correct": ("Correct! {s} s", "答對了！{s} 秒"),
    "you_wrong": ("Not this time. The answer was: {answer}", "可惜答錯了，正確答案是：{answer}"),
    "you_none": ("You didn't answer this one. The answer was: {answer}", "這題你沒有作答，正確答案是：{answer}"),
    "you_place": ("You're #{place} · {points} points", "你目前第 {place} 名 · {points} 分"),
    "you_place_1": ("You're #{place} · 1 point", "你目前第 {place} 名 · 1 分"),
    "close": ("Close", "關閉"),
    # presenter
    "question_n_of_m": ("Question {n} of {m}", "第 {n} 題，共 {m} 題"),
    "quick_fire": ("Quick-fire", "快問快答"),
    "speed_round": ("Speed round", "搶答"),
    "voting_starts_in": ("Voting starts in", "開始作答倒數"),
    "time_left_label": ("Time left", "剩餘時間"),
    "voting": ("Voting", "投票中"),
    "voting_closed": ("Voting closed", "投票已結束"),
    "start_vote": ("Start Vote", "開始投票"),
    "start_now": ("Start now", "立即開始"),
    "stop_vote": ("Stop Vote", "停止投票"),
    "clear_vote": ("Clear Vote", "清除投票"),
    "tap_again_clear": ("Tap again to clear", "再按一次清除"),
    "remote_qr_scan": ("Scan with your phone to run the presenter screen. Don't show this on the projector.",
                       "用手機掃描即可操作講者畫面。請勿投影這個畫面。"),
    "remote_qr_none": ("No public address yet, so there is no Presenter Remote link.",
                       "還沒有公開網址，所以沒有 Presenter Remote 連結。"),
    "turn_sideways": ("Turn your device sideways to present", "請將裝置轉為橫向來簡報"),
    "previous": ("◀ Previous", "◀ 上一題"),
    "next": ("Next ▶", "下一題 ▶"),
    "next_quick_fire": ("Next: Quick-fire ▶", "下一題：快問快答 ▶"),
    "next_speed_round": ("Next: Speed round ▶", "下一題：搶答 ▶"),
    "next_opens_now": ("Next: answering opens ▶", "下一題：直接開放作答 ▶"),
    "responses": ("responses", "份回應"),
    "response": ("response", "份回應"),
    "results_after_stop": ("Results will show when voting stops", "停止投票後顯示結果"),
    "open_answer": ("Open answer · up to 140 characters", "開放回答 · 最多 140 字"),
    "code": ("code", "代碼"),
    "reload_error": (
        "questions file has an error — still using the last good version:",
        "題目檔有錯誤，仍使用上一個正確版本：",
    ),
    "tunnel_restarted": ("Tunnel restarted — audience needs to rescan", "通道已重新啟動，聽眾需要重新掃描"),
    "show_answers": ("Show answers", "顯示回答"),
    "hide_answers": ("Hide answers", "隱藏回答"),
    "sorting": ("Sorting…", "排序中…"),
    "sort_failed": ("Couldn't sort", "無法排序"),
    "other_answers": ("Other answers", "其他回答"),
    "themes": ("Themes", "主題"),
    "top_answers": ("Top answers", "最多的回答"),
    "hidden_label": ("Hidden:", "已隱藏："),
    "hidden_n": ("Hidden", "已隱藏"),
    "grouping": ("Grouping…", "分組中…"),
    "no_answers_yet": ("No answers yet", "還沒有回答"),
    "checking_n": ("{n} being checked", "{n} 則審核中"),
    "join_scan_or_code": ("Scan to join, or open this address and enter the code", "掃描 QR code 加入，或開啟這個網址並輸入代碼"),
    # presenter: named mode
    "guests_n": ("{n} in the audience", "{n} 位聽眾"),
    "guest_1": ("1 in the audience", "1 位聽眾"),
    "fastest": ("Fastest", "最快"),
    "top_guests": ("Top audience", "排行榜"),
    "scoreboard": ("Scoreboard", "排行榜"),
    "col_place": ("Place", "名次"),
    "col_name": ("Name", "名字"),
    "col_points": ("Points", "分數"),
    "col_time": ("Time", "時間"),
    "names_unchecked": ("Names are not being checked", "名字未經檢查"),
    "next_pictures_total": ("Next pictures: {ready} / {total}", "下一題圖片：{ready} / {total}"),
    "next_pictures_phone": ("Next pictures: 1 phone", "下一題圖片：1 支手機"),
    "next_pictures_phones": ("Next pictures: {ready} phones", "下一題圖片：{ready} 支手機"),
    "correct": ("Correct", "正確"),
    "fastest_correct": ("Fastest correct", "最快答對"),
    "no_scores_yet": ("No scores yet", "還沒有分數"),
    # audience: title page / auto-jump
    "joined": ("You're in. Questions will appear here when voting starts.", "你已加入。開始投票時，題目會自動出現在這裡"),
}


def ui_strings(language: str) -> dict[str, list[str]]:
    """Each value is a list of lines: [en], [zh], or [en, zh] for bilingual."""
    out: dict[str, list[str]] = {}
    for key, (en, zh) in STRINGS.items():
        if language == "en":
            out[key] = [en]
        elif language == "zh-TW":
            out[key] = [zh]
        else:
            out[key] = [en, zh]
    return out
