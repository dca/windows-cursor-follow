# windows-cursor-follow

Windows 滑鼠游標跟隨效果：一隻橘白貓追著游標跑。
參考：https://www.threads.com/share/GE1S7R9Xa （@pyjerry0616）

![各動作影格在不同背景上的合成結果](docs/poses.png)

## 下載

到 [Releases](https://github.com/dca/windows-cursor-follow/releases) 下載 `cat-cursor.exe`，不必自行編譯。

## 對參考效果的理解

貼文內文、作者留言的「製作筆記」與 10 秒示範影片（以每秒 2 格抽圖檢視）都讀得到。它不是拖尾或光暈，而是**桌面寵物**：系統游標維持原樣，旁邊有一隻 3D 黑貓跟著互動。

| 參考效果 | 本專案 |
| --- | --- |
| 追著游標小跑，保持距離不擋點擊 | ✅ 太遠就追、太近就退開；視窗設為滑鼠穿透 |
| 按滑鼠時同步伸掌 | ✅ 左右鍵皆可，朝游標那一側伸掌；按住時掌會停在半空 |
| 打字時縮小、半透明 | ✅ 停止打字約 1.5 秒後恢復 |
| 閒置時撥毛球，玩累趴睡 | ✅ 閒置 8 秒玩球、18 秒睡著，有動靜會醒來 |
| 3D 模型 | ⚠️ 改用預先做好的動畫影格（`assets/cat/`），朝左時水平鏡射 |
| 跑步時身後的淡色軌跡 | ❌ 未做 |
| 片尾貓壓住游標「不讓上班」 | ❌ 未做；本程式不會移動或鎖住你的游標 |
| 打包成點兩下就能開的小程式 | ✅ 單一 exe，免安裝 |

## 使用方式（64 位元 Windows 10 1703 以上、Windows 11）

1. 把 `cat-cursor.exe` 放到任何資料夾，點兩下執行。不必安裝任何東西，也不需要其他檔案。
2. 按 **Ctrl + Shift + F12** 結束。貓不會出現在工作列，也點不到，請記住這組快捷鍵。

exe 沒有數位簽章，第一次執行時 Windows 可能會跳出 SmartScreen 警告。確認檔案來源無誤後，按「其他資訊」→「仍要執行」。

### 調整大小（選填）

在 `cat-cursor.exe` 旁邊用記事本建立 `cat-cursor.txt`，內容寫：

```
size = 220
```

數字介於 48 到 512，預設 160（坐姿約 118 像素高），會隨 Windows 的縮放比例放大。存檔後結束再重新執行即可。

## 自行編譯

在 macOS 上交叉編譯，需要 [rustup](https://rustup.rs/) 與 mingw-w64：

```sh
brew install mingw-w64
RUSTFLAGS="--remap-path-prefix=$HOME=home" \
  cargo build --release --target x86_64-pc-windows-gnu
```

`RUSTFLAGS` 那段是避免把你的使用者名稱寫進 exe。成品在 `target/x86_64-pc-windows-gnu/release/cat-cursor.exe`。Rust 版本與 target 由 `rust-toolchain.toml` 指定，rustup 會自動下載。

## 技術選擇：Rust + Win32 API

- 編譯成單一執行檔，影格與 `manifest.json` 都嵌在裡面，只用到 Windows 內建的 DLL。
- 視窗用 `UpdateLayeredWindow` 逐像素透明，毛邊能自然融入任何背景。
- 相依套件只有 `png`、`serde`、`serde_json` 與 `windows-sys`；縮放與鏡射自行實作。
- 行為、影格與視窗各自獨立，前兩者可以在 macOS 上測試。

## 隱私

程式會查詢常用按鍵是否被按下，只用來得到「有沒有在打字」這個是非值。不記錄按了哪個鍵，不寫檔，也不連網。唯一會讀取的檔案是選填的 `cat-cursor.txt`。

## 已知限制

- 以系統管理員身分執行的視窗在前景時，偵測不到打字與點擊。
- 獨占全螢幕的遊戲可能會蓋住貓。
- 各螢幕縮放比例不同時，貓的大小以啟動時的設定為準。
- 伸掌只有左右兩個方向，不會朝正上方或正下方伸。
- 剛醒來沒有專用影格，會先坐起來停頓半秒。

## 驗證狀態

```sh
cargo test                                     # 單元測試
cargo run --example preview -- docs/poses.png  # 重新產生上方的合成圖
```

- **已在 macOS 驗證**：行為邏輯、設定檔解析、影格載入與播放時間、腳底基線、鏡射、縮放後的透明邊緣；並用離線合成圖目視確認。改寫時也與先前的 Python 版逐步比對過行為與畫面。
- **尚未在 Windows 實機驗證**：exe 能否正常啟動、透明視窗的實際顯示、置頂、滑鼠穿透、不搶焦點、輸入偵測、結束快捷鍵、高 DPI 與多螢幕座標、設定檔讀取與錯誤對話框，以及實際流暢度與 CPU 用量。

## 檔案

- `src/logic.rs`：行為狀態機（距離、速度、秒數等參數在檔案開頭）
- `src/sprites.rs`：載入影格、縮放、鏡射、對齊腳底
- `src/config.rs`：解析 `cat-cursor.txt`
- `src/win.rs`：視窗、輸入與主迴圈
- `build.rs`：把影格嵌進執行檔
- `examples/preview.rs`：產生離線合成圖
- `assets/cat/`：影格與 `manifest.json`。`offsets_x` 是選填的逐格水平校正（原圖像素，正值往右），用來讓腳在換格時留在原地
