<div align="center">

<img src="logo.png" width="128" alt="繁簡保險圖示">

# 繁簡保險 Chinese Script Guard

**機器人回覆繁簡混雜？送出前自動統一成繁體或簡體**<br>
Keeps your AstrBot bot's replies in one Chinese script, Traditional or Simplified

[![AstrBot](https://img.shields.io/badge/AstrBot-%E2%89%A54.25%2C%20%3C5-4A90D9)](https://github.com/AstrBotDevs/AstrBot)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tested on Discord](https://img.shields.io/badge/tested%20on-Discord-5865F2?logo=discord&logoColor=white)](#platforms)
[![License: MIT](https://img.shields.io/badge/license-MIT-3DA639)](LICENSE)

[English](#english) | [繁體中文](#繁體中文)

</div>

## English

An [AstrBot](https://github.com/AstrBotDevs/AstrBot) plugin that keeps your bot's replies in **one Chinese script** — Taiwan Traditional (default) or Simplified.
Even with a persona that asks for Traditional Chinese, LLMs such as DeepSeek sometimes slip back into Simplified Chinese (often when refusing or getting emotional). Bots set to Simplified can drift into Traditional the same way. This plugin is a last-mile safety net right before a message is sent.

### Features
- **Pick a target script** (`target_script`): `tw` = Taiwan Traditional, `cn` = Simplified. In `cn` mode, fully Traditional sentences are converted with OpenCC `tw2sp` (e.g. 影片 → 视频); mixed sentences only get character conversion (`t2s`) so existing Simplified wording is kept.
- **Sentence-level conversion**: in `tw` mode only sentences that contain Simplified characters are converted with OpenCC `s2twp` (Taiwan vocabulary). Sentences already in Traditional Chinese are left untouched. A sentence is converted, quotes included, once it contains clear evidence of Simplified (characters outside Big5, a short list of Simplified-only characters inside Big5, or words such as 里面 / 以后). Characters that are correct in both scripts (准, 只, 表…) are not evidence, and Traditional text inside a mixed sentence is kept where possible. Kanji in Japanese sentences (with hiragana) are not treated as Simplified.
- **Protected segments**: URLs, code blocks (``` or ~~~), inline code, `<sticker>…</sticker>` tags, Discord mentions and custom emoji (`<:name:id>`) are not converted. (Tool-markup cleanup below runs first and may also remove tool-call markup shown inside code blocks; `<ref>` removal skips code.)
- **Tool-markup cleanup**: removes tool-call markup that DeepSeek occasionally leaks into plain text (`dsml` / `tool_calls` formats) and search citation tags `<ref>…</ref>`. A reply that contains nothing else is not sent.
- **Paragraph merge**: short chatty replies with blank lines are merged into one paragraph, both in the sent message and in the newly saved history. Code, lists, tables, headings and long replies are kept as-is; older history is never modified (keeps the prompt cache intact).
- **Helpers for other plugins**: plugins that send messages on their own via `context.send_message` can call `to_tw(text)` on this plugin. The reverse, `to_cn(text)`, converts Traditional to Simplified with Taiwan phrases mapped (OpenCC `tw2sp`, e.g. 影片 → 视频) — handy when matching against Simplified content such as Bilibili search or plugins written for Simplified Chinese users. It only returns a converted string; it never changes incoming or outgoing messages.
- No LLM calls, no network access.
- `enabled=false` turns off the send-time hook and paragraph merge; markup cleanup on LLM responses/history and direct `to_tw()` calls still follow `strip_tool_markup`. If OpenCC fails to load, only the conversion stops.

### Install
1. AstrBot WebUI → Plugins → Install from repository URL: `https://github.com/emily4027/astrbot_plugin_zhtw_guard`
2. The dependency `opencc-python-reimplemented` (see `requirements.txt`) is installed by AstrBot automatically. If that fails, install it into AstrBot's Python environment manually (`pip install opencc-python-reimplemented`) and reload the plugin. If OpenCC cannot be loaded, the plugin logs a warning and skips conversion.

Requirements: AstrBot `>=4.25,<5` (declared), Python 3.12+ (AstrBot's own requirement). Tested on AstrBot v4.29.4 / Python 3.12 with Discord.

### Configuration
| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Master switch for the whole plugin |
| `target_script` | `tw` | `tw` = Taiwan Traditional, `cn` = Simplified |
| `convert_to_tw` | `true` | Script conversion (both directions); turn off to keep markup cleanup and paragraph merge without converting |
| `strip_tool_markup` | `true` | Remove leaked tool-call markup and `<ref>` tags |
| `log_changes` | `true` | Log a line whenever a reply is converted |
| `merge_paragraphs` | `true` | Merge blank-line paragraphs in short replies |
| `merge_max_chars` | `300` | Replies longer than this keep their paragraphs |

### Calling from another plugin
```python
meta = self.context.get_registered_star("astrbot_plugin_zhtw_guard")
guard = getattr(meta, "star_cls", None) if meta else None
text = guard.to_tw(text) if guard else text        # before sending your own message
query = guard.to_cn(query) if guard else query     # before searching Simplified content
```

### Data & privacy
- Stores **nothing**: no files, no database, no chat history of its own. Conversion happens in memory right before sending.
- With `log_changes` on, AstrBot's log gets one line per converted reply: the session ID (UMO) and how many segments changed, **not the message text**. Logs follow AstrBot's own log retention.

### Platforms
Platform-independent (it only edits outgoing text). Discord mentions and custom emoji are protected specially; other platforms work as plain text. Used daily on Discord; WebUI chat is streaming, see limitations.

### Known limitations
- WebUI chat uses streaming; the on-decorating hook may not apply there (AstrBot logs a warning). Non-streaming platforms such as Discord work normally.
- Messages that other plugins send directly are not converted unless those plugins call `to_tw(text)`.
- Short Simplified text made only of characters that are also valid Traditional (e.g. 拉面, 一只狗) is left as is; in mostly Simplified sentences a few such characters may still be converted wrongly.

### Tests
```bash
python -m unittest discover -s tests
```
The tests stub AstrBot, so they run without an AstrBot installation.

## 繁體中文

讓 AstrBot 機器人的回覆固定用**一種字體**（繁體或簡體，可選）的插件。人格就算要求一律繁體，DeepSeek 等模型在婉拒、情緒較強時還是常偏回簡體；設定成簡體的機器人也會反過來混進繁體。這個插件是送出前的最後一道保險。

### 功能
- **選目標字體**（`target_script`）：`tw`＝繁體、`cn`＝簡體。目標簡體時，整句繁體連用詞一起換（OpenCC `tw2sp`，例：影片→视频）；混著簡體的句子只換字（`t2s`），不改壞原本的簡體用詞。
- **逐句轉換**：目標繁體時，只有含簡體字的句子才用 OpenCC `s2twp`（台灣用詞）轉換，本來就是繁體的句子不動；一句裡有明確的簡體證據才轉（含句內引文）：不在 Big5 裡的字、一小份 Big5 裡但只當簡體用的字，或「里面、以后」這類詞；准、只、表這種繁體也用的字不算。繁簡夾雜時，原本正確的繁體字盡量保留；日文句子（有平假名）的漢字不當成簡體。
- **不轉的片段**：網址、程式碼區塊（``` 或 ~~~）、行內程式碼、`<sticker>…</sticker>`、Discord 提及與自訂表情碼。（工具標記清理先執行，程式碼區塊裡的工具標記範例也可能被清掉；`<ref>` 清理會避開程式碼。）
- **清工具標記**：移除 DeepSeek 偶爾以文字洩漏的工具呼叫標記（dsml、tool calls 格式）與搜尋引用標記 `<ref>…</ref>`；清完沒內容就不送。
- **段落合併**：閒聊短回覆的空行合成一段，送出的和新存的歷史都是一段；程式碼、清單、表格、標題、長回覆不動，舊歷史不改（不破壞前綴快取）。
- **給其他插件用**：自己用 `context.send_message` 發訊息的插件，可以呼叫本插件的 `to_tw(text)`。反方向的 `to_cn(text)` 會把繁體轉成簡體並換成大陸用詞（OpenCC `tw2sp`，例：影片→视频），適合跟簡體內容比對，例如 B 站搜尋、大陸作者做的插件；它只回傳轉好的字串，不會改動收到或送出的訊息。
- 不呼叫 LLM、不連網。

### 安裝
1. AstrBot WebUI →「插件」→ 從儲存庫網址安裝：`https://github.com/emily4027/astrbot_plugin_zhtw_guard`
2. 依賴 `opencc-python-reimplemented`（見 `requirements.txt`）由 AstrBot 自動安裝；失敗時在 AstrBot 的 Python 環境手動 `pip install opencc-python-reimplemented` 後重載插件。OpenCC 載入失敗時只記警告、不做轉換。

需求：AstrBot `>=4.25,<5`、Python 3.12 以上（AstrBot 本身的需求）；在 AstrBot v4.29.4／Python 3.12＋Discord 實際使用中。設定說明見上方英文表格（WebUI 裡有中文說明）。

### 資料與隱私
- **不存任何資料**：沒有檔案、資料庫，也不另存聊天紀錄；轉換在送出前於記憶體內完成。
- `log_changes` 開著時，每轉換一則回覆會在 AstrBot 日誌記一行：對話 ID（UMO）和改了幾段，**不記訊息內容**。日誌保留多久照 AstrBot 本身的設定。

### 平台
跟平台無關（只改要送出的文字）。Discord 的提及與自訂表情碼有特別保護，其他平台當一般文字處理。每天在 Discord 使用；WebUI 聊天頁是串流，見已知限制。

### 已知限制
- WebUI 聊天頁是串流，送出前鉤子可能不生效（AstrBot 會記警告）；Discord 等不串流的平台正常。
- 其他插件直接發的訊息，除非它們呼叫 `to_tw(text)`，否則不會被轉換。
- 只由繁體也用的字組成的簡體短句（例：拉面、一只狗）不會轉；以簡體為主的句子裡，少數這類字仍可能轉錯。

## License
MIT © 2026 emily4027

The plugin icon (`logo.png`) is **not** covered by MIT: character design by ZipZipPipe and 上善無形, redrawn for this plugin, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (no commercial use).<br>
圖示 `logo.png` 不在 MIT 範圍：角色造型 ZipZipPipe、上善無形，本插件重新繪製，CC BY-NC-SA 4.0，不能商用。
