"""繁簡保險（zhtw_guard，原繁體保險）：機器人要送出的文字如果混進另一種字體，送出前統一成設定的字體（target_script：tw 台灣繁體／cn 簡體）。

起因：即使人格要求一律繁體，DeepSeek 等模型在婉拒、情緒較強時常偏回簡體。這裡是送出前的保險。

做法：
- 關閉 convert_to_tw 只停止送出前與 to_tw() 的簡轉繁，工具標記清理、段落合併及 to_cn() 照常。
- on_decorating_result（送出前鉤子）：只處理文字（Plain）；逐句檢查，有簡體字的句子才用 OpenCC s2twp
  轉成台灣繁體與用詞，本來就是繁體的句子原樣保留（避免把刻意引用的「視頻」「信息」這類說法也改掉）。
  繁簡夾雜的句子，原本就正確的繁體字盡量保留（「不准」不變「不準」）；日文句子的漢字不當成簡體。
- 網址、``` 或 ~~~ 程式碼區塊、`行內程式碼`、<sticker>…</sticker>、Discord 的 @提及與表情碼 <:名稱:id> 不轉。
- 其他插件自己用 context.send_message 主動發的訊息不經過這個鉤子；它們可以呼叫本插件的 to_tw(text)。
- 反方向：其他插件要跟簡體內容比對（例：B 站搜尋）時，可以呼叫 to_cn(text) 轉簡體。
- WebUI 聊天頁有串流，送出前鉤子在串流時可能不生效（AstrBot 會記警告）；Discord 等不串流的平台正常。
不呼叫 LLM、不連網、不改人格與對話歷史以外的東西。

段落合併：模型的短回覆常固定寫成好幾段，又會學自己歷史裡的格式，人格規則擋不住。
- 模型回完、存進歷史前，把短回覆的空行合成一段，所以送出的和歷史裡的都是一段。
- 只改這一則新回覆，舊歷史不動，避免破壞模型的前綴快取。
- 程式碼、清單、表格、標題和超過字數上限的內容不合併；指令的回覆不經過。

工具標記清理：移除 DeepSeek 偶爾以文字形式洩漏進回覆的工具呼叫標記（dsml、tool calls 格式）與搜尋引用標記 <ref>…</ref>。
"""

from __future__ import annotations

import re

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Plain
from astrbot.core.message.message_event_result import ResultContentType
from astrbot.api.star import Context, Star

# 不轉的片段：程式碼區塊、行內程式碼、sticker 標籤、網址、Discord 提及／表情碼
_PROTECT = re.compile(
    r"```.*?```"
    r"|~~~.*?~~~"
    r"|`[^`\n]+`"
    r"|<sticker>.*?</sticker>"
    r"|https?://\S+"
    r"|<a?:\w+:\d+>"
    r"|<[@#][!&]?\d+>",
    re.S | re.I,
)
# 句子切點：句末標點或換行（保留在前一句）
_SENT = re.compile(r"[^。！？!?\n]*[。！？!?\n]?")

_BLANK = re.compile(r"\n[ \t]*(?:\n[ \t]*)+")
_STICKER = re.compile(r"<sticker>.*?</sticker>", re.S)
_STRUCT = re.compile(r"```|^\s*(?:[-*•]\s|\d+[.、)]\s|#{1,6}\s|>\s)|^\s*\|.*\|\s*$", re.M)
_ENDS_URL = re.compile(r"https?://\S+$")
_NO_SEP_AFTER = "。！？!?…⋯~～，、；：,;:」』）)]】》"

# 僅辨識明確的模型工具呼叫標記，不碰一般 XML/HTML 或普通尖括號文字。
_TOOL_MARKER = re.compile(r"</?[|｜](?:dsml[|｜][^>\n]*|tool[_▁][a-z_▁]*[|｜])>?", re.I)
_DSML_OPEN = re.compile(r"<[|｜]dsml[|｜]\s*calls\s*>", re.I)
_DSML_CLOSE = re.compile(r"</[|｜]dsml[|｜]\s*calls\s*>", re.I)
_TOOL_BEGIN = re.compile(r"<[|｜]tool[_▁]calls[_▁]begin[|｜]>", re.I)
_TOOL_END = re.compile(r"<[|｜]tool[_▁]calls[_▁]end[|｜]>", re.I)


# 搜尋引用標記 <ref>…</ref>（AstrBot 網路搜尋要求附引用，模型照做就跟著送出）；連前面的空白一起拿掉
_REF = re.compile(r"[ \t]*<ref>[^<>\n]{0,200}</ref>", re.I)
_CODE = re.compile(r"```.*?```|`[^`\n]+`", re.S)


def strip_refs(text: str) -> tuple[str, bool]:
    """移除引用標記；程式碼區塊與行內程式碼裡的不動。"""
    if not text or "<ref>" not in text.lower():
        return text, False
    out: list[str] = []
    pos = hits = 0
    for m in _CODE.finditer(text):
        seg, n = _REF.subn("", text[pos:m.start()])
        out += [seg, m.group(0)]
        hits += n
        pos = m.end()
    seg, n = _REF.subn("", text[pos:])
    out.append(seg)
    hits += n
    return ("".join(out).strip(), True) if hits else (text, False)


def strip_tool_markup(text: str) -> tuple[str, bool]:
    """移除 DeepSeek 文字型工具呼叫區塊、殘留標記與引用標記。"""
    if not text:
        return text, False
    text, ref_hit = strip_refs(text)
    if not _TOOL_MARKER.search(text):
        return text, ref_hit  # 沒有工具標記：沒有引用時原樣回傳（連空白都不動）
    # block parsing preserves surrounding prose and consumes all nested content.
    for opening, closing in ((_DSML_OPEN, _DSML_CLOSE), (_TOOL_BEGIN, _TOOL_END)):
        while True:
            start = opening.search(text)
            if not start:
                break
            end = closing.search(text, start.end())
            text = text[:start.start()] + (text[end.end():] if end else "")
    text = _TOOL_MARKER.sub("", text)
    text = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text)
    return text.strip(), True


def merge_paragraphs(text: str, max_chars: int = 300) -> str:
    """短回覆的空行合成一段；有結構或太長就原樣回傳。"""
    if not text or not _BLANK.search(text):
        return text
    body = text.strip()
    if len(_STICKER.sub("", body).strip()) > max_chars or _STRUCT.search(body):
        return text
    paras = [p.strip() for p in _BLANK.split(body) if p.strip()]
    if len(paras) < 2:
        return text
    out = paras[0]
    for para in paras[1:]:
        if not _STICKER.sub("", para).strip():  # sticker 標籤維持獨立一行，交給表情包插件處理
            out += "\n" + para
        elif _ENDS_URL.search(out) or para.startswith(("http://", "https://")):
            out += " " + para
        elif out[-1] in _NO_SEP_AFTER:
            out += para
        elif out[-1].isalnum():
            out += "，" + para
        else:  # 表情或顏文字結尾
            out += " " + para
    return out


# 判斷「有沒有簡體」：OpenCC 會改的字不一定是簡體（准、只、背、表、台…正確繁體也這樣寫），只有下面三種才算證據。
# 1. 會被改、又不在 Big5（cp950）裡的字：这、个、软…
# 2. 在 Big5 裡、但台灣幾乎只當簡體看的字；姓名用字（云、筑）、地名（庄）與兩岸通用的異體字不列
_BIG5_SIMPLIFIED = frozenset(
    "么几儿听坏夸愿扑挂荐虫并万与价优体党厂吨圣复宁岭异忏怀怜惊扰据机极构柜气泞洁痒确离种网羡肮胜腊蜡蚕茧蝎触赶适篱")
# 3. 單字都是正體字、合起來才看得出是簡體的詞；前後的排除是避開「鄰里面臨」「那里長說」「皇后面前」「若干活動」
_SIMPLIFIED_WORDS = re.compile(
    r"里面(?![臨對積])|[哪那這心家手夜嘴屋眼夢]里(?![長民程])"
    r"|于是|[關對由至等在位]于(?!先生|小姐|老師)"
    r"|[以之最然今背前]后|(?<![皇太王天影歌])后[來面悔果天]"
    r"|(?<![若相])干[嘛啥什活掉脆]|(?<![里裡方])面包(?![含括圍])"
    r"|苹果|女仆|放松|特征|象征|征求")
# 整句轉換時 OpenCC 會改錯的詞，裡面的字保留原樣（「猜不准」「不准确」除外，那是「準」）
_KEEP_WORDS = re.compile(
    r"(?<![猜看算说說拿瞄时時])不准(?![确確备備])|[只才]准(?![确確备備])|老娘|背包|儀表|只剩|克制|胜肽|拮据|老么|么[兒妹女弟]")
# 日文句子（平假名；顏文字常用的の、つ、っ、づ、へ 不算）：日文漢字「学、会、体」不能當簡體證據
_JAPANESE = re.compile(r"[ぁ-ゖ](?<![のつっづへ])")


def _encodable(ch: str, codec: str) -> bool:
    try:
        ch.encode(codec)
        return True
    except UnicodeEncodeError:
        return False


def _keep_tai(src: str, out: str) -> str:
    """台灣慣用「台」：原文寫台、沒有臺時，s2twp 轉出來的臺一律改回台（不靠逐字對齊，詞彙轉換改了長度也有效）。"""
    if "台" not in src or "臺" in src:
        return out
    return out.replace("臺", "台")


class ZhtwGuard(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None) -> None:
        super().__init__(context)
        self.config = config or {}
        self._s2t = None
        self._s2twp = None
        self._tw2sp = None
        self._t2s = None
        try:
            import opencc

            # 用來找「哪些字會被改」（是不是簡體再由 _simplified_at 判斷）：用 s2tw（含台灣異體字），s2t 會把繁體的「群、吃、床、峰」改成「羣、喫…」，
            # 整句純繁體也被當成有簡體，接著 s2twp 改用詞（例：通過→透過）
            self._s2t = opencc.OpenCC("s2tw")
            self._s2twp = opencc.OpenCC("s2twp")
        except Exception as e:
            logger.warning(f"[zhtw_guard] 載入 OpenCC 失敗，繁體保險不會生效：{e!r}")
        try:
            import opencc

            self._tw2sp = opencc.OpenCC("tw2sp")
            self._t2s = opencc.OpenCC("t2s")
        except Exception as e:
            logger.warning(f"[zhtw_guard] 載入 OpenCC tw2sp 失敗，to_cn 會原樣回傳（繁體保險不受影響）：{e!r}")

    def _cfg(self, key: str, default):
        try:
            v = self.config.get(key, default)
        except Exception:
            return default
        return default if v is None else v

    # ------------------------------------------------------------ 給其他插件用
    def _target(self) -> str:
        return "cn" if str(self._cfg("target_script", "tw")).strip().lower() == "cn" else "tw"

    def normalize(self, text: str) -> str:
        """依目標字體統一：tw 等同 to_tw()；cn 只把含繁體字的句子轉簡體，本來就是簡體的句子不動。"""
        if self._target() == "tw":
            return self.to_tw(text)
        if not text:
            return text
        if self._cfg("strip_tool_markup", True):
            text, _ = strip_tool_markup(text)
        if not text or not self._cfg("convert_to_tw", True) or self._t2s is None or self._tw2sp is None:
            return text
        try:
            out: list[str] = []
            pos = 0
            for m in _PROTECT.finditer(text):
                out.append(self._convert_plain_cn(text[pos:m.start()]))
                out.append(m.group(0))
                pos = m.end()
            out.append(self._convert_plain_cn(text[pos:]))
            return "".join(out)
        except Exception as e:
            logger.debug(f"[zhtw_guard] 轉簡體失敗，原樣送出：{e!r}")
            return text

    def _convert_plain_cn(self, seg: str) -> str:
        if not seg:
            return seg
        parts = []
        for s in _SENT.findall(seg):
            if s and self._t2s.convert(s) != s:  # 這句有繁體字
                # 整句繁體才連用詞一起換（影片→视频）；混著簡體的只換字，免得簡體「程序」被 tw2sp 改成「进程」
                mixed = self._s2t is not None and self._has_simplified(s)
                s = self._t2s.convert(s) if mixed else self._tw2sp.convert(s)
            parts.append(s)
        return "".join(parts)

    def to_tw(self, text: str) -> str:
        """把文字裡含簡體的句子轉成台灣繁體；本來就是繁體的句子不動。轉不了就原樣回傳。"""
        if not text:
            return text
        if self._cfg("strip_tool_markup", True):
            text, removed = strip_tool_markup(text)
            if removed:
                logger.info(f"[zhtw_guard] 已移除工具呼叫標記（{len(text)} 字）")
        if not text or not self._cfg("convert_to_tw", True) or self._s2t is None or self._s2twp is None:
            return text
        try:
            out: list[str] = []
            pos = 0
            for m in _PROTECT.finditer(text):
                out.append(self._convert_plain(text[pos:m.start()]))
                out.append(m.group(0))
                pos = m.end()
            out.append(self._convert_plain(text[pos:]))
            return "".join(out)
        except Exception as e:
            logger.debug(f"[zhtw_guard] 轉換失敗，原樣送出：{e!r}")
            return text

    def _convert_plain(self, seg: str) -> str:
        if not seg:
            return seg
        parts = []
        for s in _SENT.findall(seg):
            found = self._simplified_at(s) if s else None
            if found:
                s = self._convert_sentence(s, found)
            parts.append(s)
        return "".join(parts)

    def _convert_sentence(self, s: str, found: set[int]) -> str:
        """轉換含簡體的句子；原本就正確的繁體字先換成佔位字，轉完再換回來，免得被一起改壞。"""
        plain = self._t2s.convert(s) if getattr(self, "_t2s", None) is not None else s
        # 只有繁體才有的字（個、壞、過…）一律保留；它們不少於簡體字時，這句以繁體為主，准、只、表這類兩可的字也保留
        trad = {i for i, (a, b) in enumerate(zip(s, plain)) if a != b} - found if len(plain) == len(s) else set()
        keep = set(trad)
        for m in _KEEP_WORDS.finditer(s):
            keep.update(range(*m.span()))
        if trad and len(trad) >= len(found):
            out = self._s2t.convert(s)
            keep |= {i for i, (a, b) in enumerate(zip(s, out)) if a != b} - found
        masked = "".join(chr(0xF0000 + i) if i in keep else c for i, c in enumerate(s))
        out = "".join(s[ord(c) - 0xF0000] if 0 <= ord(c) - 0xF0000 < len(s) else c for c in self._s2twp.convert(masked))
        return _keep_tai(s, out)

    def _simplified_at(self, s: str) -> set[int]:
        """這句裡確定是簡體的字的位置（判準見 _BIG5_SIMPLIFIED 上方說明）；空的就是沒有簡體。"""
        out = self._s2t.convert(s)
        changed = {i for i, (a, b) in enumerate(zip(s, out)) if a != b}
        if not changed:
            return changed
        japanese = bool(_JAPANESE.search(s))
        found = {i for i in changed if (s[i] in _BIG5_SIMPLIFIED or not _encodable(s[i], "cp950"))
                 and not (japanese and _encodable(s[i], "cp932"))}
        if not japanese:
            for m in _SIMPLIFIED_WORDS.finditer(s):
                found |= changed & set(range(*m.span()))
        for m in _KEEP_WORDS.finditer(s):  # 老么、胜肽、拮据
            found -= set(range(*m.span()))
        return found

    def _has_simplified(self, s: str) -> bool:
        return bool(self._simplified_at(s))

    def to_cn(self, text: str) -> str:
        """反方向：繁體轉簡體（OpenCC tw2sp，連台灣用詞一起換，例：影片→视频、軟體→软件）。

        給要跟簡體內容比對的地方用，例如 B 站搜尋、簡體標籤的表情包庫、大陸作者的插件指令。
        網址、程式碼、sticker 標籤、Discord 提及與表情碼不轉；轉不了就原樣回傳。不影響送出前的繁體保險。
        """
        if not text or self._tw2sp is None:
            return text
        try:
            out: list[str] = []
            pos = 0
            for m in _PROTECT.finditer(text):
                out.append(self._tw2sp.convert(text[pos:m.start()]))
                out.append(m.group(0))
                pos = m.end()
            out.append(self._tw2sp.convert(text[pos:]))
            return "".join(out)
        except Exception as e:
            logger.debug(f"[zhtw_guard] 轉簡體失敗，原樣回傳：{e!r}")
            return text

    # ------------------------------------------------------------ 段落合併
    def _merge(self, text: str) -> str:
        if not self._cfg("enabled", True) or not self._cfg("merge_paragraphs", True):
            return text
        try:
            return merge_paragraphs(text, int(self._cfg("merge_max_chars", 300)))
        except Exception as e:
            logger.debug(f"[zhtw_guard] 段落合併失敗，原樣送出：{e!r}")
            return text

    def _merge_response(self, resp) -> None:
        chain = getattr(getattr(resp, "result_chain", None), "chain", None)
        if chain:
            for comp in chain:
                if isinstance(comp, Plain) and isinstance(comp.text, str):
                    comp.text = self._merge(strip_tool_markup(comp.text)[0]) if self._cfg("strip_tool_markup", True) else self._merge(comp.text)
        elif resp is not None and resp.completion_text:
            text = strip_tool_markup(resp.completion_text)[0] if self._cfg("strip_tool_markup", True) else resp.completion_text
            resp.completion_text = self._merge(text)

    # priority 1000：先合併，後面的插件（記憶等）拿到的就是合併後的文字
    @filter.on_llm_response(priority=1000)
    async def merge_response(self, event: AstrMessageEvent, resp, *args, **kwargs):
        if getattr(resp, "role", "assistant") == "assistant":
            self._merge_response(resp)

    # AstrBot 在 on_llm_response 之前就建好歷史訊息，這裡同步最後一則，歷史才會是一段
    @filter.on_agent_done(priority=1000)
    async def merge_history(self, event: AstrMessageEvent, run_context, resp, *args, **kwargs):
        messages = getattr(run_context, "messages", None) or []
        if not messages or getattr(messages[-1], "role", "") != "assistant":
            return
        strip = bool(self._cfg("strip_tool_markup", True))
        content = messages[-1].content
        if isinstance(content, str):
            messages[-1].content = self._merge(strip_tool_markup(content)[0] if strip else content)
            return
        for part in content or []:
            if isinstance(getattr(part, "text", None), str):
                part.text = self._merge(strip_tool_markup(part.text)[0] if strip else part.text)

    # ------------------------------------------------------------ 送出前鉤子
    # priority 500：排在大多數送出前處理（預設 0）之前，
    # 讓後面插件記錄下來的文字也是繁體。
    @filter.on_decorating_result(priority=500)
    async def guard(self, event: AstrMessageEvent, *args, **kwargs):
        if not self._cfg("enabled", True):
            return
        result = event.get_result()
        chain = getattr(result, "chain", None) if result is not None else None
        if not chain:
            return
        if self._cfg("strip_tool_markup", True):
            removed_chars = 0
            for comp in chain:
                if isinstance(comp, Plain) and isinstance(comp.text, str):
                    cleaned, removed = strip_tool_markup(comp.text)
                    if removed:
                        removed_chars += len(comp.text) - len(cleaned)
                        comp.text = cleaned
            if removed_chars:
                logger.info(f"[zhtw_guard] 送出前移除工具呼叫標記（{removed_chars} 字）")
                # 只有「清過標記」且整則沒有別的內容（圖片、貼圖等）才不送；純圖片回覆照常送
                if not any(not isinstance(c, Plain) or (isinstance(c.text, str) and c.text.strip()) for c in chain):
                    if hasattr(event, "clear_result"):
                        event.clear_result()
                    else:
                        result.chain = []
                    logger.warning(f"[zhtw_guard] 整則只剩工具呼叫標記，不送出（移除 {removed_chars} 字）")
                    return
        changed = 0
        convert = self._cfg("convert_to_tw", True)
        is_llm = getattr(result, "result_content_type", None) == ResultContentType.LLM_RESULT
        for comp in chain:
            if isinstance(comp, Plain) and isinstance(comp.text, str) and comp.text:
                if is_llm:  # 保險：萬一這則沒經過上面的鉤子
                    comp.text = self._merge(comp.text)
                if not convert:
                    continue
                new = self.normalize(comp.text)
                if new != comp.text:
                    comp.text = new
                    changed += 1
        if changed and self._cfg("log_changes", True):
            what = "繁體轉成簡體" if self._target() == "cn" else "簡體轉成繁體"
            logger.info(f"[zhtw_guard] 送出前把{what}：{event.unified_msg_origin}（{changed} 段）")
