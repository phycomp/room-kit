# Plan：room-kit 模組庫＋cubicrouter＋展示服務（2026-11-30）

> 狀態：使用者已授權全數實作（金流除外，不再詢問）。依 `writing-plans` 技能建立。
> 上層決策：`~/高科技/3d模型市集與獲利切入.md` 第八節；既有知識庫 `~/model-marketplace` RULES.md（本機禁用外部付費 API、金流不串接）。

## Context

本機已有通過 `VERIFY_OK` 的無頭 Blender 模組庫（19 模組、6×5m 樣品屋、5 視角、2 份 GLB）。既有商業模式命名為 **cubicrouter**，希望把「市集上架／展示服務／通路路由」串成一條鏈，但目前只有分析文件，沒有可執行的中介層。本次要交付可重現的 repo，讓 A（工具鏟子）成為 B（在地共創）與 C（AI 前台）的共用底座。

## 失敗情境（TDD 先寫紅燈）

1. 通路表沒有同時覆蓋 game/render 與 print 兩個市場 → 測試失敗。
2. cubicrouter 只輸出檔名，沒有繁中/英文標題、授權分層、定價建議與上傳限制 → 測試失敗。
3. 列印通路在沒有 STL 時被標成可直接上架 → 測試失敗（必須標 `needs_derivative`）。
4. 展示頁沒有帶免責宣告或沒有引用 manifest 的 render → 測試失敗。
5. 產生的上架包含任何 key/token 字樣 → 測試失敗。

## 檔案與責任

| 檔案 | 責任 |
|---|---|
| `build.py`、`verify.py` | 從 `~/modular-home-kit` 原樣搬入，保持可重現 |
| `README.md`、`LICENSE`、`ASSET-LICENSE.md` | 重現指令、模組清單、非施工宣告、授權 |
| `cubicrouter/__init__.py` | 套件標記 |
| `cubicrouter/channels.py` | 通路定義：市場、格式、分潤、是否有公開上傳 API、定價建議 |
| `cubicrouter/listing_router.py` | 讀 manifest → 產多通路上架包（`index.json` + `packages/<key>/listing.md`） |
| `cubicrouter/showcase.py` | 由 manifest 產靜態展示頁（HTML）與創作者用的 model-card |
| `cubicrouter/cli.py` | `python3 -m cubicrouter.cli packages|showcase` |
| `app.py`、`requirements.txt` | Streamlit：模組庫／cubicrouter／展示服務／驗證 四頁 |
| `tests/test_listing_router.py` | 上述 1/2/3/5 的紅燈測試 |
| `tests/test_showcase.py` | 上述 4 的紅燈測試 |
| `docs/superpowers/plans/...` | 本檔 |

## 任務（每項可獨立驗收）

1. **T1 紅燈**：建立 `tests/test_listing_router.py`、`tests/test_showcase.py`，執行 `python3 -m unittest discover -s tests` 必須失敗（模組不存在）。
2. **T2 綠燈 cubicrouter**：實作 `channels.py` + `listing_router.py`，讓 T1 的 router 測試全綠。
3. **T3 綠燈 showcase**：實作 `showcase.py` + `cli.py`，讓 T1 的展示頁測試全綠。
4. **T4 Streamlit**：實作 `app.py`（四頁），`python3 -m py_compile app.py` 通過；不使用外部付費 API、不碰金流。
5. **T5 實際產生**：用正式 manifest 跑 CLI，產出 `examples/out/` 的上架包與展示頁；範圍：Fab/Cults3D/PIXUP/Gumroad/GitHub 五包 + index + showcase。
6. **T6 沉澱與發布**：repo 層級 git identity（照本機 profile：ontxac / ontxac@gmail.com）、`gh repo create phycomp/room-kit --public --push`、更新 `~/高科技` 索引與成果摘要。

## 驗收指令

```bash
cd ~/room-kit
python3 -m unittest discover -s tests -v
python3 -m py_compile app.py cubicrouter/*.py
python3 -m cubicrouter.cli packages --manifest ~/3d-deliverables/output/modular-home-kit.manifest.json --assets ~/3d-deliverables/output --out examples/out
python3 -m cubicrouter.cli showcase --manifest ~/3d-deliverables/output/modular-home-kit.manifest.json --assets ~/3d-deliverables/output --out examples/out --creator "Room Kit" --title "模組化家庭空間套件"
python3 verify.py ~/3d-deliverables/output   # 必須仍為 VERIFY_OK
```

## 約束

- 不寫入任何 API key / token / 密碼；`.gitignore` 排除 `*.env`、`*.pem`、憑證檔。
- 不串接金流；cubicrouter 只做上架包與展示，付款留給既有商城/外部平台。
- 本機側不呼叫外部付費 API；展示頁用本機 render，不載入遠端 3D CDN。
- 所有交付物保留免責宣告：視覺化／模擬用，非建築師簽證圖，不可施工。
