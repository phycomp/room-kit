# room-kit × cubicrouter

無頭 Blender 模組化家庭空間套件，以及把單一模型來源變成多通路商品的 **cubicrouter**（OpenRouter-style routing 商業模式的正式命名）。

> 免責宣告：**視覺化／模擬用，非建築師簽證圖，不可施工。**

## 這個 repo 解決什麼

| 層 | 檔案 | 做什麼 |
|---|---|---|
| 源頭 | `build.py` | 以 `bpy` 程序化產生 19 個模組＋6m×5m 樣品屋 |
| 驗證 | `verify.py` | 檢查 manifest、GLB、重新載入、算圖差異 |
| **cubicrouter** | `cubicrouter/` | 用途 → 格式 → 授權 → 通路，產出「可直接貼上」的上架包 |
| 展示服務 | `cubicrouter/showcase.py`、`app.py` | 替自己或創客產靜態展示頁與 model-card |
| 前台 | `app.py` | Streamlit 五頁：模組庫／cubicrouter／展示服務／驗證／金流 |
| 金流 | `payments/` | provider 抽象、費率試算、訂單、webhook 驗證、CLI |

**設計限制（誠實講）**：Fab、CGTrader、Cults3D、PIXUP 多無公開上傳 API，所以 cubicrouter 只產包，不自動上傳；只對有 API 的通路（GitHub Release、自有商店）保留未來全自動的空間。金流已串接，但本機預設 `mock` provider，不呼叫外部付費 API、不產生真實扣款。

## 商業模式定位

cubicrouter 把原本三件分開的事串成一條鏈：

```
[bpy 模組庫 / 客製案 / 文創共創]
            ↓ 單一 manifest
      [cubicrouter 路由]
   ├─ game/render → GLB → Fab / CGTrader
   ├─ print       → STL/3MF → Cults3D / Thangs / Printables
   ├─ 中文在地    → PIXUP
   ├─ 自有商店    → Gumroad / Payhip
   └─ 展示/接案   → Streamlit 展示頁 → GitHub / 社群 / 展場
            ↓
[展示服務：自家導流 + 替創客做展示頁收費]
            ↓
[AI 前台：Rakazo 詢問 → 配置 → 報價 → 追蹤]
```

- 市集上架 = cubicrouter 的輸出端（被動收入＋曝光）
- 展示服務 = 信任層（接案入口，不是單純作品集）
- cubicrouter = 中介層（一稿多格式、多授權、多語上架包）

## 模組清單

- **結構（6）**：木地板、實牆、開窗牆、門洞牆、矮隔牆、天花板
- **客餐廳（7）**：三人沙發、茶几、電視櫃＋電視、餐桌＋四椅、書架、植栽、地毯
- **私領域（4）**：雙人床、床頭櫃、衣櫃、書桌＋椅
- **廚浴（2）**：廚房流理台、浴室設備組

原型只建一次；模組庫與樣品用「連結複製」共用 mesh data。單位為 meter，原點在地面中心。

## 重現

```bash
# 1. 產生模型（需要本機 Blender）
MODEL_RES=800 MODEL_SAMPLES=24 \
  blender -b --factory-startup --python-exit-code 1 \
    --python build.py -- /path/to/output

# 2. 驗證交付
python3 verify.py /path/to/output

# 3. cubicrouter 上架包
python3 -m cubicrouter.cli packages \
  --manifest /path/to/output/modular-home-kit.manifest.json \
  --assets /path/to/output \
  --out examples/out \
  --channels fab cults3d pixup gumroad github

# 4. cubicrouter 展示頁
python3 -m cubicrouter.cli showcase \
  --manifest /path/to/output/modular-home-kit.manifest.json \
  --assets /path/to/output \
  --out examples/out \
  --creator "在地創客工作站" --title "三件共創樣品"

# 5. Streamlit 前台
streamlit run app.py

# 6. 金流（預設 mock，免金鑰、不扣款）
python3 -m payments.cli quote --amount 29 --provider stripe
python3 -m payments.cli quote --amount 29 --provider newebpay --currency twd
python3 -m payments.cli checkout --amount 29 --item "三件共創樣品" --creator "在地創客工作站"
python3 -m payments.cli orders

# 7. 測試
python3 -m unittest discover -s tests -v
```

### 金流設定（只有需要真實收款時才做）

| 環境變數 | 用途 |
|---|---|
| `PAYMENT_PROVIDER` | `mock`（預設）或 `stripe` |
| `STRIPE_SECRET_KEY` | Stripe secret key；**只從 env 讀，绝不寫入 repo** |
| `STRIPE_WEBHOOK_SECRET` | 驗證 webhook 簽章 |
| `PAYMENT_MODE` | 使用 live key 時必須明確設為 `live`；預設 `test` |
| `PAYMENT_ORDERS_PATH` | 訂單 JSONL 路徑，預設 `.payments/orders.jsonl`（已 gitignore） |

真實收款前需自行申請 Stripe 帳號並設定 webhook；repo 內沒有任何金鑰。台灣在地小量建議藍新 NewebPay（費率試算已內建，API 需合約後再接）。完整決策依據：`~/高科技/3D渲染引擎與格式盈利分析.md`。

`examples/out/` 是以上指令的實際產出範例，可直接查看 `index.json`、`packages/*/listing.md` 與 `showcase/index.html`。

## 現有 verified 成果

正式輸出（本機）：`~/3d-deliverables/output/`，`VERIFY_OK`：19 模組、137 library instances、341 sample instances、137 共用 mesh datablock、6,310 頂點、5 視角、兩份 GLB 重新載入通過。

完整分析與台灣創客名單：`~/高科技/3d模型市集與獲利切入.md`。

## 授權

程式碼 MIT；模型資產 CC BY 4.0，見 [ASSET-LICENSE.md](./ASSET-LICENSE.md)。
