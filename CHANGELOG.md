# Changelog

## 0.3.1 - 2026-12-03
- 送出前拿掉搜尋引用標記 `<ref>…</ref>`（含 `<ref>none</ref>`）和它前面多出來的空白；程式碼區塊與行內程式碼裡的不動。只剩引用標記的回覆不送出。新存進歷史的這則也一起清。

## 0.3.0
- 移除 DeepSeek 以文字形式洩漏的工具呼叫標記與區塊（dsml、tool calls 格式）。靈感來自 astrbot_plugin_proactive_chat 的 [issue #129](https://github.com/Pancakes-Labs/astrbot_plugin_proactive_chat/issues/129) 回報，程式碼獨立撰寫。
- 在主動發送轉換、LLM 回覆與送出前清理；清理後沒有內容時不送出。

## 0.2.0
- 短回覆的空行合成一段，送出和新存的歷史都是一段；程式碼、清單、表格、標題和超過 300 字的內容不動，舊歷史不改。

## 0.1.0
- 送出前逐句檢查，含簡體字的句子用 OpenCC `s2twp` 轉成台灣繁體；網址、程式碼、`<sticker>`、Discord 提及與表情碼不轉。
