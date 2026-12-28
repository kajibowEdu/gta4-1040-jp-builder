# GTA IV 1.0.4.0 日本語化パック ビルダー

Steam 版 **Grand Theft Auto IV: The Complete Edition**（以下 CE）の**公式日本語データ**から、
**1.0.4.0（patch 4）にダウングレードした GTA IV** で使う日本語化パックを、**自分の PC 上で生成**するツールです。

このリポジトリと配布 ZIP には、ゲームのファイル（`.gxt` / `.wtd` / `.rpf` / `.img` など）や他の有志訳は**一切入っていません**。
日本語の文章とフォントは、ビルダーを実行したときにあなたの CE フォルダから読み込みます。

- [クイックスタート](#クイックスタート)
- [AI エージェント向けクイックスタート](#ai-エージェント向けクイックスタート) → 詳細は [AGENT_GUIDE.md](AGENT_GUIDE.md)

> このリポジトリ（ビルダー・ASI プラグイン・ドキュメント・データ）は、Anthropic の **Claude Opus 5.5** を用いて作成しました。

## 特徴

- **ダブルクリックか 1 コマンドで生成**：`build_jp_pack.bat` を実行してフォルダを答えるだけ。
- **Steam CE の自動検出**：レジストリと `libraryfolders.vdf` から CE フォルダを探します（見つからなければ指定できます）。
- **自動バックアップ付きの適用と、完全な復元**：元のファイルは `_jp1040_backup\` に保存し、`restore` で元に戻します。
- **Python 3 の標準ライブラリだけ**で動きます（pip での追加インストール不要）。
- 日本語描画用の **ASI プラグインのソース付き**（`asi\`）。配布 ZIP にはこのソースからビルドした `.asi` が入っています。

## 前提

| 必要なもの | 説明 |
|---|---|
| Steam 版 GTA IV: The Complete Edition | 正規に購入・インストール済みであること。ここから日本語データを読み込みます（読み取りのみ）。**`Program Files` / `Program Files (x86)` 以外の場所にインストールしてください**（下の「インストール先の注意」）。 |
| 1.0.4.0 にダウングレードした GTA IV | CE とは**別のフォルダ**に、[GTA IV Downgrader](https://gtaforums.com/topic/976691-gta-iv-downgrader/) の **Version 1.7** で作ったもの（下の「1.0.4.0 の用意」）。`GTAIV.exe` が 1.0.4.0（SHA-256 `9b97e454…409873`）で、英語の `common\text\american.gxt` がそのまま残っていること。 |
| ASI Loader | 1.0.4.0 環境で `.asi` を読み込めること（ダウングレーダーに含まれる `xlive.dll` / `dinput8.dll` 等）。 |
| Python 3.9 以上 | <https://www.python.org/> から。インストール時に「Add python.exe to PATH」にチェック。 |
| Windows 10 / 11 | |

### インストール先の注意（Steam / Rockstar Games Launcher）

Steam や Rockstar Games Launcher（RGL）で GTA IV をダウンロード・インストールするときは、
**`C:\Program Files\` と `C:\Program Files (x86)\` の下を避けて**ください。
これらのフォルダは Windows の保護対象で、ダウングレーダーや ASI Loader、このビルダーのバックアップ作成が
権限エラーで失敗したり、ファイルが別の場所（VirtualStore）に書き込まれたりすることがあります。

- 例: `C:\Games\Steam`、`C:\SteamLibrary`、`D:\SteamLibrary`、`C:\Games\Rockstar Games` など
- Steam 本体が `Program Files (x86)` にある場合は、Steam の「設定 > ストレージ」で別のライブラリフォルダ（例 `C:\SteamLibrary`）を追加し、GTA IV をそこへインストール（または移動）します。
- 1.0.4.0 にダウングレードしたコピーも `Program Files` 以外（例 `C:\Games\GTAIV-1040`）に置いてください。
- CE の自動検出は Steam のライブラリ設定（`libraryfolders.vdf`）を読むので、どのライブラリフォルダに入れても見つかります。見つからない場合は `--steam` で指定します。

### 1.0.4.0 の用意（GTA IV Downgrader 1.7）

1.0.4.0 へのダウングレードには、gtaforums の [GTA IV Downgrader](https://gtaforums.com/topic/976691-gta-iv-downgrader/) のページにある
**旧版の GTA IV Downgrader Version 1.7（1.6 GB）**を使います。

1. 上のページを開き、**「THIS IS THE OLD VERSION OF THE IV DOWNGRADER!」と書かれた折りたたみ部分**を開きます。
2. その中の **「GTA IV Downgrader Version 1.7 (1.6 GB)」** をダウンロードします（ページ先頭の新しい版ではありません）。
3. ダウングレーダーの説明に従い、Steam CE をコピーした**別のフォルダ**（`Program Files` 以外）を 1.0.4.0 にします。Steam CE の本体フォルダは変更しないでください。
4. できたフォルダの `GTAIV.exe` が 1.0.4.0（SHA-256 `9b97e454eb445e6467a70c1867c532e4de328d1dc35b2261ff35f669eb409873`）であることを確認します。このビルダーは、違う場合は適用を止めます。

ダウングレーダーは第三者のツールで、このリポジトリには含まれていません。

### Microsoft Defender の誤検知対策

1.0.4.0 の実行ファイル、ASI Loader（`xlive.dll` / `dinput8.dll` など）、`.asi` プラグイン（このツールの `GTAIV_1040_JapaneseFont.asi` を含む）は、
ゲームのメモリを書き換える仕組みのため、Microsoft Defender に**誤って**ブロック・隔離されることがあります。

- **セキュリティ全体（リアルタイム保護など）はオフにしないでください。**
- 代わりに、**1.0.4.0 のゲームフォルダだけ**を除外に登録します:
  「Windows セキュリティ」→「ウイルスと脅威の防止」→「ウイルスと脅威の防止の設定 > 設定の管理」→「除外 > 除外の追加または削除」→「除外の追加 > フォルダー」で
  1.0.4.0 のフォルダ（例 `C:\Games\GTAIV-1040`）を選びます。Steam CE のフォルダや C ドライブ全体などは登録しないでください。
- **すでに隔離された場合**: 「ウイルスと脅威の防止」→「保護の履歴」で該当の項目を開き、内容を確認してから「操作 > 復元」（または「許可」）を選びます。復元後、ファイルが元の場所に戻ったことを確認してください。
- ファイルは信頼できる入手元（このリポジトリの Release、ダウングレーダーの配布ページ）のものだけを使ってください。

### ダウングレード後の起動方法

1.0.4.0 にした後は、**Steam クライアントの「プレイ」や、Steam が作ったデスクトップ／スタートメニューのショートカットから起動しないでください。**
Steam や Rockstar Games Launcher の整合性チェック・自動更新によって、Complete Edition に巻き戻されたり、ファイルが壊れたりするおそれがあります。

- 必ず **1.0.4.0 フォルダ直下の `GTAIV.exe` を直接起動**します（例 `C:\Games\GTAIV-1040\GTAIV.exe` をダブルクリック）。
- よく使う場合は、`GTAIV.exe` を右クリック →「ショートカットの作成」で作ったショートカットをデスクトップなどに置いてください。
- Steam CE 本体（Steam のライブラリにあるもの）はそのまま残し、日本語化に必要なデータの読み取り元として使います。

## クイックスタート

0. 上の「インストール先の注意」と「1.0.4.0 の用意」に従って、CE と 1.0.4.0 のフォルダを用意します。
1. [Releases](../../releases) から `gta4-1040-jp-builder-v1.0.5.zip` をダウンロードして、好きな場所に展開します。
2. `build_jp_pack.bat` をダブルクリックします。
3. Steam CE が自動で見つかります。続けて **1.0.4.0 のゲームフォルダ**（`GTAIV.exe` があるフォルダ）を入力します。
4. `dist\GTAIV-1040-JP\` にパックが生成されます。「今すぐ適用しますか?」に `y` と答えると、バックアップを取ってから 1.0.4.0 フォルダへ入れます。
5. **1.0.4.0 フォルダの `GTAIV.exe` を直接**起動し（Steam からは起動しない）、`オプション > Display > 字幕` を ON にします。

コマンドで実行する場合（PowerShell / コマンドプロンプト）:

```bat
build_jp_pack.bat build --game "D:\Games\GTAIV-1040"            :: 生成のみ
build_jp_pack.bat build --game "D:\Games\GTAIV-1040" --apply    :: 生成して適用
build_jp_pack.bat status --game "D:\Games\GTAIV-1040"           :: 状態を確認
build_jp_pack.bat restore --game "D:\Games\GTAIV-1040"          :: 元に戻す
```

CE が自動で見つからないときは `--steam "E:\SteamLibrary\steamapps\common\Grand Theft Auto IV"` を付けます。
PowerShell 版は `powershell -ExecutionPolicy Bypass -File .\build_jp_pack.ps1 build --game "..."` です。

## AI エージェント向けクイックスタート

AI エージェント（Claude Code など）に導入を任せる場合は、[AGENT_GUIDE.md](AGENT_GUIDE.md) を読ませてください。要点:

1. **CE の場所**: `python build_jp_pack.py build` は CE を自動検出します（`--steam` で指定も可）。必要なのは `GTAIV\common\text\japanese.gxt` と `GTAIV\pc\textures\fonts_j.wtd` で、読むだけです。
2. **1.0.4.0 の場所**: GTA IV Downgrader Version 1.7 で作ったフォルダで、`GTAIV.exe` の SHA-256 が `9b97e454eb445e6467a70c1867c532e4de328d1dc35b2261ff35f669eb409873` のフォルダ。CE 本体フォルダとは別です。
3. **非対話で一発実行**（引数を付ければ入力待ちになりません）:
   ```bat
   python build_jp_pack.py build --steam "<CEフォルダ>" --game "<1.0.4.0フォルダ>" --apply
   python build_jp_pack.py status --game "<1.0.4.0フォルダ>"
   python tools\verify_pack.py dist\GTAIV-1040-JP "<1.0.4.0フォルダ>\_jp1040_backup\common\text\american.gxt"
   ```
4. **安全ルール**: `Program Files` 配下のフォルダには書き込まない（利用者にほかの場所への移動を案内する）／CE は読み取り専用（適用先に指定すると拒否）／適用前に自動バックアップ／ASI Loader を追加で入れない・同じ `.asi` を `scripts\` などに二重配置しない／生成物を配布しない／Defender はオフにせず 1.0.4.0 フォルダだけ除外。
5. **確認とロールバック**: ゲームは 1.0.4.0 フォルダの `GTAIV.exe` から直接起動（Steam 経由は不可）。一度起動後 `status` で `jp_font_1040.log` の「フック 7 箇所 / font4 / 日本語グリフ」が OK か確認。問題があれば `python build_jp_pack.py restore --game "<1.0.4.0フォルダ>"`。

利用者が自分の AI エージェントに貼る指示の例:

```text
https://github.com/kajibowEdu/gta4-1040-jp-builder の AGENT_GUIDE.md に従って、
私の PC の GTA IV 1.0.4.0 フォルダ「D:\Games\GTAIV-1040」に日本語化パックを
生成・適用し、検証結果を報告してください。Steam 版 CE のフォルダは変更しないこと。
```

## 生成物

`dist\GTAIV-1040-JP\`（1.0.4.0 フォルダと同じ配置）:

| ファイル | 中身 | 作り方 |
|---|---|---|
| `common\text\american.gxt` | 1.0.4.0 用 8bit 日本語 GXT（524 テーブル / 59,801 キー） | CE の `japanese.gxt` を 1.0.4.0 のキー構成に合わせて変換 |
| `pc\textures\fonts.wtd` | 日本語フォント（font4） | CE の `pc\textures\fonts_j.wtd` をそのままコピー |
| `GTAIV_1040_JapaneseFont.asi` | 1.0.4.0 で日本語グリフを描画するプラグイン | `asi\` のソースからビルド |
| `pack-manifest.json` | 入力と出力の SHA-256、変換の統計 | |

`common\data\fonts.dat` と `GTAIV.exe` は変更しません。

**生成したパックはあなたのゲームのデータを含むため、他の人へ配布しないでください。** 友だちには、このビルダー（Release の ZIP）を渡して各自で生成してもらってください。

### 変換の中身

- 1.0.4.0 英語 `american.gxt` の全キーについて、CE `japanese.gxt` の同じキーの日本語を使います（ASCII の 0x8000 フラグを外し、日本語のグリフ番号はそのまま 2 バイト化）。
- `~1~` / `~a~` や `~INPUT_*~` などのタグが 1.0.4.0 の英語と一致しない訳は使いません。`~x~` の除去など、機械的な調整だけを行います（`jp1040\convert.py`）。
- CE に日本語がないキーの一部（約 290 件）は、このプロジェクトで新しく書いた訳（`data\translations.tsv`）で補います。
- マウスのボタン・ホイールのキー名（短い表記と長い表記の 15 件、`data\keep_english.tsv`）は、キーアイコンの枠内が 1 バイト文字しか描けないため英語のまま残します（設定画面のキー割り当て表示も英語）。
- ASI はゲームの大文字変換（地図の地区名など）で日本語の 2 バイト文字を変換しないようにしています（「フランシス国際空港」の「際」などが別の字に化けるのを防ぐ）。
- それ以外は 1.0.4.0 の英語のまま表示されます（例：CE で削除された旧ラジオ曲の表示や会話、開発用の文字列）。

生成例（このリポジトリの検証時）: 日本語のエントリ 36,516 件 / 59,801 件。

## トラブルシューティング

| 症状 | 対処 |
|---|---|
| `.asi` や `xlive.dll`、`GTAIV.exe` が消えた／起動しない | Microsoft Defender の隔離の可能性。「保護の履歴」から復元し、1.0.4.0 フォルダだけを除外に登録（上の「Microsoft Defender の誤検知対策」）。 |
| ゲームが CE（最新版）に戻った、ファイルが壊れた | Steam / RGL から起動した可能性。1.0.4.0 を作り直し、今後は `GTAIV.exe` を直接起動。 |
| `適用` が「1.0.4.0 ではありません」で止まる | `GTAIV.exe` が 1.0.4.0 でない（巻き戻り・別フォルダ指定）。フォルダと SHA-256 を確認。 |
| 日本語にならない | `status` で `jp_font_1040.log` を確認。ログが無ければ ASI Loader が `.asi` を読んでいない（Defender の隔離も確認）。 |
| バックアップ作成や適用で権限エラー | フォルダが `Program Files` 配下にある。別の場所へ移動（上の「インストール先の注意」）。 |

## バックアップとアンインストール

- `apply` は最初に、上書きする 3 ファイル（無かったものは「無かった」こと）を `<1.0.4.0 フォルダ>\_jp1040_backup\` に保存します。
- `restore` はバックアップから元のファイルを戻し、追加した `.asi` を削除して、ハッシュが元と一致することを確認してからバックアップフォルダを消します。
- Steam CE の本体フォルダは読み取るだけで、適用先に指定すると拒否します。

## ソースからのビルド

`.asi`（x86 DLL）は Visual Studio 2019/2022 か Build Tools（「C++ によるデスクトップ開発」）でビルドします。

```bat
asi\build_asi.bat
copy asi\build\GTAIV_1040_JapaneseFont.asi bin\
```

`/Brepro` 付きでビルドするので、同じコンパイラなら同じバイナリになります。

## 開発者向け

- `jp1040\` … GXT 読み書き、変換、Steam 検出、適用・復元
- `data\glyph_map.tsv` … Unicode → font4 グリフ番号（自作訳に必要な文字だけ）。第三者の文字表は使わず、CE の `fonts_j.wtd` のグリフ画像から独自に求めました（`tools\derive_glyph_map.py`）。
- `data\translations.tsv` … このプロジェクトで書いた訳 / `data\ce_aliases.tsv` … CE の別キーの訳を使う対応表 / `data\ce_tag_fixes.tsv` … タグだけの修正 / `data\keep_english.tsv` … 英語（ASCII）のまま残すキー（キーアイコン内に描かれるマウス系のキー名）
- `tools\verify_pack.py` … 生成した GXT の構造・エンコード・グリフ・タグの検査
- `tools\cleanroom_audit.py` … リポジトリ・Git 履歴・ZIP にゲームデータ等が混入していないかの検査

## クレジット

- 作成: kajibowEdu（Anthropic の **Claude Opus 5.5** を用いて作成）

## 権利・免責

- コード・スクリプト・ドキュメント・`data\` のファイルは [MIT License](LICENSE) です。
- Grand Theft Auto、Rockstar Games、Take-Two Interactive は各社の商標です。本プロジェクトは各社と関係がなく、承認も受けていません。
- 本ツールの使用は自己責任です。ゲームの改造は利用規約に従ってください。オンラインモードでの使用は避けてください。
- 生成したパック（ゲーム由来のデータを含む）の再配布は禁止です。
