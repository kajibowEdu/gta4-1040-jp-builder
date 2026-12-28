# AGENT_GUIDE — AI エージェント向け 自動導入ガイド

このファイルは、AI コーディングエージェントが利用者の PC で GTA IV 1.0.4.0 日本語化パックを
**対話なしで**生成・適用・検証・復元するための手順書です。上から順に実行してください。
コマンドは Windows の PowerShell を想定しています（`cmd.exe` でも同じ引数で動きます）。

## 0. 守ること（安全ルール）

1. **Steam CE の原本は読み取り専用。** `...\steamapps\common\Grand Theft Auto IV\` の中のファイルを変更・移動・削除しない。ビルダーは CE フォルダへの適用を拒否します。
2. **適用は 1.0.4.0 のフォルダだけ。** `GTAIV.exe` の SHA-256 が `9b97e454eb445e6467a70c1867c532e4de328d1dc35b2261ff35f669eb409873` でなければ止まります。`--force` は利用者が明示的に求めたときだけ使う。
3. **バックアップはビルダーに任せる。** `apply` が上書き前の 3 ファイルを `<1.0.4.0>\_jp1040_backup\` に保存します。このフォルダを消さない・編集しない。
4. **ASI Loader を追加しない。** 1.0.4.0 環境には通常すでに入っています（`xlive.dll` / `dinput8.dll` など）。別の Loader を重ねて入れない。`GTAIV_1040_JapaneseFont.asi` を `scripts\` や `plugins\` にもコピーしない（二重読み込みになります。ビルダーは検出すると止まります）。
5. **生成物を配布しない。** `dist\` の中身はゲームのデータを含みます。アップロード・コミット・共有をしない。
6. **`Program Files` / `Program Files (x86)` の下には書き込まない。** CE や 1.0.4.0 のフォルダがそこにある場合は作業を止め、`C:\Games\...` や `C:\SteamLibrary\...` など別の場所へのインストール（Steam は「設定 > ストレージ」でライブラリを追加して移動）を利用者に案内する。CE を読むだけならそのままでもかまいません。
7. **Microsoft Defender（セキュリティ全体）をオフにしない。** `.asi` / ASI Loader / 1.0.4.0 の `GTAIV.exe` が誤検知で隔離された場合も、除外に登録するのは **1.0.4.0 のゲームフォルダだけ**。除外の登録（管理者権限の操作）は利用者に依頼するか、利用者の明示的な許可を得てから `Add-MpPreference -ExclusionPath "<1.0.4.0フォルダ>"` を使う。隔離済みなら「Windows セキュリティ > ウイルスと脅威の防止 > 保護の履歴」からの復元を案内する。
8. **ゲームを Steam / RGL から起動しない・起動させない。** 1.0.4.0 にした後は `<1.0.4.0フォルダ>\GTAIV.exe` を直接起動する（`steam://` URL や Steam のショートカットは使わない）。Steam / RGL の整合性チェックや自動更新で CE に巻き戻る・壊れるおそれがあります。
9. `GTAIV.exe` や `common\data\fonts.dat`、セーブデータ、レジストリは変更しない（ビルダーも触りません）。

## 1. 準備

```powershell
python --version            # 3.9 以上。無ければ py -3 --version を試す
```

Release の ZIP（`gta4-1040-jp-builder-v1.0.4.zip`）を展開したフォルダで作業します。
リポジトリを clone した場合は `bin\GTAIV_1040_JapaneseFont.asi` がないので、Release の ZIP から `bin\` を取るか、
`asi\build_asi.bat` でビルドして `bin\` にコピーします（Visual Studio Build Tools が必要）。

## 2. 入力フォルダを特定する

### 2-1. Steam CE（読み取り元）

ビルダーが自動検出します（レジストリ `HKCU\Software\Valve\Steam\SteamPath` と
`steamapps\libraryfolders.vdf` の各ライブラリの `steamapps\common\Grand Theft Auto IV`）。
必要なファイルは次の 2 つで、どちらも**読むだけ**です。

- `GTAIV\common\text\japanese.gxt`（公式日本語テキスト、16bit GXT）
- `GTAIV\pc\textures\fonts_j.wtd`（公式日本語フォント。`font4` 2048×2048 を含む）

`GTAIV\common\text\american.gxt`（CE の英語）も、キーの対応を調べるために読みます。

自動検出の結果を確かめるには:

```powershell
python -c "import sys; sys.path.insert(0,'.'); from jp1040 import steam; print(steam.find_steam_ce())"
```

空のリストなら、利用者に CE の場所を聞いて `--steam "<パス>"` で渡します。

### 2-2. 1.0.4.0 フォルダ（適用先）

1.0.4.0 は、https://gtaforums.com/topic/976691-gta-iv-downgrader/ のページの
「THIS IS THE OLD VERSION OF THE IV DOWNGRADER!」の折りたたみの中にある
**「GTA IV Downgrader Version 1.7 (1.6 GB)」**で作ったものを使います（ページ先頭の新しい版ではありません）。
まだ無い場合、エージェントはダウングレードを勝手に実行せず、利用者にこのツールで
Steam CE の**コピー**（`Program Files` 以外の場所）を 1.0.4.0 にしてもらいます。

- 利用者が指定したフォルダ、または `GTAIV.exe` の SHA-256 が上の値と一致するフォルダ。
- CE のフォルダとは**別**で、`Program Files` / `Program Files (x86)` の下ではないこと。
- `common\text\american.gxt` が 1.0.4.0 の英語（SHA-256 `1f69fc293daba3be91ccf82e80329887169a2d71befc3cb789c065e4392d6898`）であること。
  すでに日本語パックを適用済みの場合、ビルダーは `_jp1040_backup\` の英語版を自動で使います。

```powershell
Get-FileHash "<1.0.4.0>\GTAIV.exe" -Algorithm SHA256
```

## 3. 一発でビルドして適用（非対話）

引数を付けて実行すると入力待ちになりません。

```powershell
python build_jp_pack.py build --steam "<CEフォルダ>" --game "<1.0.4.0フォルダ>" --apply
```

- `--steam` は省略可（自動検出）。
- 生成だけなら `--apply` を外します。出力先を変えるなら `--out "<フォルダ>"`。
- 生成済みのパックを後から入れるときは `python build_jp_pack.py apply --game "<1.0.4.0フォルダ>"`。

終了コード 0 が成功です。0 以外ならメッセージを利用者に伝え、`--force` で押し切らないこと。

## 4. 自動検証

### 4-1. 生成物の検査（ゲーム起動前）

```powershell
python tools\verify_pack.py dist\GTAIV-1040-JP "<1.0.4.0フォルダ>\_jp1040_backup\common\text\american.gxt"
```

すべての項目が `0` で、終了コード 0 なら合格です（キー集合・順序、2 バイト符号、グリフの存在、タグ）。
`dist\GTAIV-1040-JP\pack-manifest.json` の `files` の SHA-256 と、適用先の 3 ファイルのハッシュが一致することも確認できます。

```powershell
python build_jp_pack.py status --game "<1.0.4.0フォルダ>"
```

3 ファイルとも「日本語パック適用中」になっていれば適用は成功です。

### 4-2. ゲーム起動後の確認

利用者に **1.0.4.0 フォルダの `GTAIV.exe` を直接**（Steam 経由ではなく）起動してメインメニューまで進んでもらい、終了後に再度 `status` を実行します。
ASI は起動時に `<1.0.4.0フォルダ>\jp_font_1040.log` を書きます。`status` は次の 3 行を確認します。

| ログの文字列 | 意味 |
|---|---|
| `All 6 hooks installed: ok=1` | 1.0.4.0 の 6 箇所へのフックに成功 |
| `Captured font4 texture` | 日本語フォント（font4）を読み込めた |
| `First JP glyph drawn!` | 日本語の文字を実際に描画した |

`Signature mismatch` がある場合は `GTAIV.exe` が 1.0.4.0 ではありません（Steam 経由の起動で巻き戻った可能性）。ログ自体が無い場合は ASI Loader が `.asi` を読んでいません。
`.asi` / `xlive.dll` などが消えていれば Microsoft Defender の隔離を疑い、保護の履歴からの復元と、1.0.4.0 フォルダだけの除外登録を利用者に案内します（安全ルール 7）。
メインメニューが「スタート / オプション / ガイド / 終了」の日本語で表示されれば成功です。

## 5. ロールバック（元に戻す）

```powershell
python build_jp_pack.py restore --game "<1.0.4.0フォルダ>"
```

バックアップから元のファイルを戻し、追加した `.asi` を削除し、ハッシュを確認してから `_jp1040_backup\` を削除します。
適用後に利用者が別の Mod で同じファイルを変えていた場合は止まります。その場合は利用者に確認してください。

## 6. 報告のテンプレート

```text
- CE フォルダ: <パス>（読み取りのみ）
- 1.0.4.0 フォルダ: <パス>（GTAIV.exe SHA-256 一致）
- 生成: 日本語 <n> 件 / 59,801 キー、verify_pack.py すべて 0
- 適用: status で 3 ファイル「日本語パック適用中」、バックアップ <パス>
- 起動確認: jp_font_1040.log のフック / font4 / 描画 = OK / 未確認
- 元に戻す方法: python build_jp_pack.py restore --game "<1.0.4.0フォルダ>"
```

## 7. 利用者がエージェントに貼る指示の例

```text
https://github.com/kajibowEdu/gta4-1040-jp-builder の AGENT_GUIDE.md を読み、その手順と安全ルールに従って、
私の GTA IV 1.0.4.0 フォルダ「D:\Games\GTAIV-1040」に日本語化パックを生成・適用してください。
Steam 版 GTA IV CE のフォルダは読み取りのみで、変更しないこと。--force は使わないこと。
Microsoft Defender はオフにせず、必要なら 1.0.4.0 フォルダだけの除外を私に確認してから行うこと。ゲームは Steam ではなく GTAIV.exe から直接起動すること。
最後に verify_pack.py と status の結果、元に戻すコマンドを報告してください。
```
