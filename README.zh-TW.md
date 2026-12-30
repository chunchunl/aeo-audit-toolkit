# AEO Audit Toolkit｜AI 網站可讀性健檢

[English](README.md)

在網站發布前檢查初始 HTML 能不能讀到重要文字、基本結構化資料與爬蟲規則。範例網站為虛構圖書館；沒有私人網站程式碼或真實分析資料。

## 快速開始

Python 3.11 以上，不需安裝套件、API Key 或資料庫。

```sh
python -m aeo_audit --root example --base-url https://example.org --expect "Books can be borrowed for 14 days."
python -m unittest discover -s tests -v
```

將自己的網站建置輸出（或伺服器初始 HTML 快照，而非 JS 執行後 DOM）放入資料夾，並提供網站根目錄的 robots.txt、llms.txt 與 sitemap.xml：

```sh
python -m aeo_audit --root dist --base-url https://example.org --expect "重要產品說明" > audit-report.json
python -m aeo_audit --root dist --base-url https://example.org --page products/index.html --expect "第二個產品"
```

預設掃描整個資料夾的 HTML；--expect 預設檢查 index.html，也可用 --page 指定頁面。base-url 僅提供網站脈絡，不會發出網路請求。JSON 報告 exit code：有錯誤 1、指令不合法 2、其餘 0。

## 檢查項目

- 初始 HTML 靜態文字（排除 script、style、template、標記隱藏及 aria-hidden 的區塊）；非實際瀏覽器渲染或圖片 OCR。
- 標題、語系、H1、canonical、description、圖片 alt（空 alt 可能是裝飾圖）及 meta robots。
- JSON-LD 語法與類型清單；不是完整 Schema.org 驗證。
- sitemap.xml 解析摘要、llms.txt Markdown 標題；不下載連結或遞迴 sitemap。
- 分開顯示搜尋與訓練用途的爬蟲規則。未取得檔案或不支援的編碼規則顯示 unknown；支援常用群組、萬用字元、結尾符號與最長規則優先，非完整 RFC 或各廠商實作。

## 正確解讀

爬蟲規則允許、實際爬取、被 AI 引用及推薦是不同的概念；模型訓練授權也與搜尋不同。禁止訓練並不等於錯誤，Google-Extended 也不是 Google Search 的爬蟲。llms.txt 是選用提案。此工具不預測 AI 排名，不檢測 WAF、HTTP Header、CSS、網站登入或實際 AI 引擎。官方參考連結見英文 README。

本機離線執行、沒有遙測。報告可能含檔名和自行設定的預期文字，分享前請檢查。MIT 授權。
