# 公開API一覧

表記揺れの半角カナ合成は固定表28組で行い、Python内蔵Unicodeに依存しない（既存対応表は不変）。計画の規則記録に合成表SHAを含め、旧規則で承認した検索計画を自動で読み替えない。対応Pythonと依存導入の制限はREADME参照。

読取りビュー→共通形状/文字枠→位置検索→明示した文字の表記揺れ検索→承認付き編集のつながりはdocs/reading_to_editing.md。詳細上限/count/summaryの既存機能と未判定/切詰めをそこで整理し、新しいcursor/別プロセス継続は追加していない。

共通結果はedit_resultの3関数とEditExecutionError.resultを使う。schema5ではCadDocument31名に対応し、旧窓口で直接未登録だった4名もこの契約内だけ許可する。既定の旧許可表/例外/戻り値は維持する。docs/edit_results.mdを読む。

ソースのASTから名前・引数・既定値・委譲先を抽出し、説明/拒否条件は実装の分岐を確認して記述した。各項目には実装の参照先を示す。`safe_edit` は `__all__` にある公開関数を掲載する。

schema_profile="rebro_schema0"は読取り/無編集別名保存専用。以下のCadDocument編集31APIは、このモードでは引数の有効性によらず変更前に拒否する。既定strictの編集条件は各項目に示す。このread-onlyモードでの編集は未対応。通常の編集には専用normalizationのschema6計画で別承認・別名出力後、strictで開く。schema以外のバイトを変更せず、欠けた短線を復元せず、元のパレットをJw_cad環境の値に置き換えない。正規化と業務編集は別計画/承認。

他CAD出力は取込む前に見た目も確認する。提供されたRebro 2026 Rev.6 build0918.1310ではDXFの長さ1未満の短線71本の欠落、TFAS 14eとJw_cad10.03.7による直接DXF読込みでは全体のブロック化、提供された10.03.7再保存例では図形の保存欄が一致してもパレット変化を観測した。各版/入力での観測で一般化しない。欠落がDXF読込み段階かJWW書出し段階かは区別できない。直接読込みは欠落やパレットを修復しない。詳細はusage_guide.md。

計画の編集28操作（ほかに開発環境専用GUI1操作）、直接未登録の4操作と別保存経路のAPIはplan_api_coverage.md。追加要素/定義は型別名、層群/レイヤ/定義はresource_targetsでレビューする。インストールしたファイルと動作は `jwwkit check` で確認できる。空テンプレートの場所は `jwwkit.template_path()` で取得できる。開発ログ/GUI/生成ツールは配布しない。

JWFの読取り専用入口はjwf。JwfDocument/JwfSettingはopen/getで取得し、適用・編集・書出しAPIはまだ持たない。詳しくはdocs/jwf_readonly.md。

線記号変形のデータ（JW_OPT4.DAT など）の読取り専用入口はline_symbolのLineSymbolFile/list_line_symbol_files。見本で確かめた形の記号はdraw_line_symbolで開いた図面に描ける。データを書き換えるAPIは持たない。詳しくはdocs/line_symbol_data.md。

独立図面比較はdrawing_comparison.compare_drawings/write_comparison。設計変更は群を指定して比較し、編集確認はexecute_planの実行記録と出力名.changes.jsonを使う。diff_reportは同一元図面の編集前後専用で、用途を区別する。対応範囲とcomplete判定はdocs/drawing_comparison.mdを読む。JWFはJwfDocument.get/summary/diff/compare_drawing、JwfSetting.values/numberで宣言を読む。環境適用/書出し/図面同期は未実装。個人JWFとAI_settings_summary.jsonは配布せず、別PCでもローカルに用意する。

CadDocument、JwwDocument、LegacyDocumentなどは `jwwkit` から直接読み込める。個別の機能は `jwwkit.record_reader`、`jwwkit.hatch_geometry`、`jwwkit.safe_edit` などを使う。内部Cursor・シリアライズ関数、重複する実装委譲関数、model_entity、record()等は除外した。CadDocument/JwsDocumentの内部保存情報を必要とする自動生成コンストラクタも対象外。

`cad`はCadDocument、`new`はJwwDocument。要素番号は設定を除いた現在の0始まり公開番号で、削除/置換で変わる。rawは原記録、未保存編集はgeometry/attributesを見る。paperは紙面mm、realは実寸mm。文字/ハッチ角度は度、円弧/参照/変換角度はrad。DXF原点補正をAPI座標に加えない。

```python
from jwwkit import CadDocument, JwsDocument
from jwwkit import JwwDocument, Line, Text
from jwwkit.safe_edit import write_plan, verify_plan, execute_plan, snapshot
```

プロパティは括弧なしで参照する。CadDocumentのsource/version/header/entities/metadata_settings/diagnostics/block_definitions、JwsDocumentのversion/base_point/group_scales/bounds/reserved/entities/block_definitions/sha256はデータ属性。CadBlockDefinition.name_infoは保存名解釈の読取プロパティでblock_name_infoを委譲する（`jwwkit.model.common_entities`）。CadEntity/CadBlockDefinitionは返却データ型で、内部状態を手動構築するコンストラクタは省略する。要素モデルの引数はdataclassフィールド定義であり、field(default_factory=...)は引数を省略した際に補助モデル群を新規生成する意味で、利用者がfield(...)を渡す指定ではない。

建築図の差し替えはset_entity_attributes/set_group_state/import_group/align_two_pointsとsafe_editを組み合わせるガイド手順であり、単独の汎用置換メソッドは存在しない。 配布ガイドのplan_building_replacementは同じ建築群・両図面1/100・仮点2組・倍率1の移動/回転を扱う。異縮尺の差し替えは計画前拒否、allow_scaleやsync_scaleで回避しない。距離/角度許容は毎回指定し、計画と実行をチャット承認で分ける。平行移動/5度回転の実図面受入れ済み範囲であり、任意の版/画像/入れ子/未知文字様式等へは拡張しない。旧建築を非表示にしてもDXFで非表示が維持される保証はない。削除は人の確認後に別計画で行う。

API範囲とGUI受入れは別に判定する。JWS700公開読込みと入れ子平坦化、業務18件で観測したJWS230読込み・平坦配置を追加。JWKはユーザー指定で対象外。

## 開く・保存

### `CadDocument.open`

```python
CadDocument.open(path: str | Path, *, include_metadata: bool=False, schema_profile: str='strict', allow_invalid_text: bool=False, allow_unverified_point_styles: bool=False)
```

既存図面を読み、要素と保存用の原情報を保持する。

対応範囲・拒否条件：観測済みv600/v700と、読取り専用の古い版（下）。schema_profile="strict"既定。明示"rebro_schema0"はschema0のv600のSen/Enko/Moji/Ten/Solid/Block/List、v700のSen/Enko/Moji/Ten/Solid/Block/List/Sunpou（形はread_recordsの項。#174）だけの読取り/無編集別名保存用で、31編集APIと直接編集の保存を拒否。混在/他クラス/画像へ広げない。include_metadata=Falseは設定を公開要素から除く。未知構造/診断付きは保存不能の場合がある。今のJw_cad（10.03.6で確認）がv6形式で保存した図面（ファイルの版600、要素のクラスの版がすべて700）も、既定のstrictで開ける。要素の並びはv600のまま。無編集の別名保存は原本とバイト一致（include_metadata=Trueで開いた場合は無編集の別名保存だけ）。編集はv600と同じ条件で保存でき、宣言はすべてクラスの版700で書き、末尾は付けない。ただし、図面に宣言のないクラスの要素が要る保存（ソリッドのない図面へのソリッドの追加、定義のない図面でのブロックの作成など）と、import_groupは拒否する（Jw_cadでVer.7.00形式に保存し直せば、その編集ができる）。600と700の混在、ほかのクラスの版の組み合わせは拒否する。ブロック定義が10,000個を超える図面も読める（ezjww 0.7.14から。#117）。定義がとても多い図面は、読込みと保存に時間がかかることがある。ezjwwが定義を返さないのにjwwkitが定義を数えた図面は、照合できないため`RecordError`（`ezjww returned no block definitions`）で拒否し、ezjwwが定義の一覧・要素の一覧・同梱の画像の区間を最後まで読めなかった図面（診断`BLOCK_LIST_TRUNCATED`・`ENTITY_LIST_TRUNCATED`・`IMAGE_LIST_TRUNCATED`）も拒否する（#117、#124）。実際に途中で切れた図面では、先にjwwkit自身の読取りが`RecordError`（`Truncated record`など）で止まり、jwwkitが全部読めたのにezjwwがこれらの診断を返したときは、照合の前に`RecordError`（`Block definition list truncated`・`Entity list truncated`・`Image list truncated`）で拒否する。古い版（#17）：観測した組（ファイルの版, クラスの版）だけを読取り専用で開く。（230,230）（300,300）（351,351）は実物の図面、（230,700）（300,700）（351,700）（420,700）は今のJw_cadが古い形式で保存した見本による。（420,700）の根拠は見本1件だけ。（420,0）（420,1）（420,230）（420,310）（300,1）（351,1）（230,65535）（#41）は手元の図面（作者の手元にある、非公開の図面）だけを根拠とする（jwwkitとezjwwの一致、損失のない書き直し、Jw_cad 10.03.6で保存し直した図面との比べで、違いがすべてJw_cadが保存し直すときの変化だったこと。VERIFICATION.mdの5・6）。（420,420）（#170）は、手元の図面163件でのjwwkitとezjwwの一致と、損失のない書き直しだけを根拠とする（Jw_cadで保存し直した図面との比べはしていない。VERIFICATION.mdの47）。この値だけを受け付け、ほかの値は拒否する。ヘッダーは公式の説明の区間の表どおりに読み、本文は線幅（351以上）・寸法のSXFの部分（420以上）・点のコード（252以上）の条件で読む。420未満の寸法は、ezjwwと同じくsxf_mode=None、補助の線・点は空。252未満の点の線種番号は0と1だけ。古い版の大きな個数は（230,700）と（420,0）と（420,420）と（420,230）（下の長い参照の形のときだけ）だけ（（420,420）の根拠は図面1件だけ）。（420,230）の大きな図面は、参照の番号 32769 から先のクラスの参照をすべて 0x7fff+DWORD で書く形（手元の図面6件。#174）を読み、同じ形で書き戻す（結果のreference_formに"map_count"）。ほかの番号での切り替え、切り替えの後の短い参照、ほかの組でのこの形、JWSでのこの形は拒否する（参照の番号32769がクラスの宣言で、最初の長い参照がそれより後の図面も拒否する）。要素が65535個未満で同じ書き方の図面も同じ決まりで読むが、その形は手元の図面では見つかっていない。この形の根拠は、手元の図面6件でのjwwkitとezjwwの一致と損失のない書き直しだけで、Jw_cadで保存し直した図面との比べはしていない（VERIFICATION.mdの50）。無編集の別名保存は原本とバイト一致。31編集API・import_group・直接編集の保存・版の変換（versionを変えた保存）は拒否し、Jw_cadでVer.7.00形式に保存し直す道を示す。v220・v252、ほかの組（（420,2）、（300,0）など）、宣言の混在、宣言のない古い版は拒否する。252以上の版で、点の線種が1・100以外の点（2・5など）は、既定ではどの組でも拒否する（`allow_unverified_point_styles`はread_documentの項）。同梱の画像（v700の末尾、#19）：0〜256枚。区間は原本のバイトのまま保ち、作り直さない。入れ物（名前が.gzで終わる、大きさの欄、gzipがちょうど1つ、ほどいた大きさの一致、余りなし、1枚128MB・合計512MBの上限）は厳しく検査する。中身はJw_cadが元のファイルのまま入れるので、BMP・JPEG・PNG・GIF・TIFFを、それぞれの公開の仕様の決まりとして最後まで矛盾なく読めることで確かめる（画素は読まない）。形式の終わり（JPEGのEOI、PNGのIEND、GIFの終わりの印、BMPの画素）の後ろの余り、BMPのファイルの大きさの欄・RLEの画像の大きさの欄の食い違い、124バイトの情報部のBMPの画素と色の情報の間の隙間・色の情報の後ろの余り、TIFFの奇数の位置のIFDは、拒否せずに受け入れ、embedded_imagesのtrailing_bytesとnotesに記録し、verified=Falseにする。形式を始まりから終わりまで読めない（途中で切れる、区切りの長さが超える、画素がファイルに収まらない、CRCが合わないなど）ときだけ拒否する。拡張子（bmp、jpg/jpeg/jpe、png、gif、tif/tiff）と中身の形式が合うこと。壊れた形は`Invalid embedded image:`、5形式以外の中身や拡張子、圧縮しない同梱、BMPのBI_JPEG/BI_PNG/BI_ALPHABITFIELDSは`Embedded image unverified:`で拒否する。Jw_cadの出力として確かめていない組み合わせは拒否せず、embedded_imagesと集計のembedded_imagesのverified=Falseで示す。集計のembedded_imagesにもtrailing_bytesとnotesがあり、印付きで受け入れた画像（notesあり）と、確かめていない形の画像（notesが空）を区別できる。編集した保存でも区間は原本のまま。v700で、同梱されていない名前を指す^@BM%temp%文字が新しくできる保存は拒否する。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L66)。

```python
cad = CadDocument.open('input.jww')
```

### `CadDocument.save`

```python
CadDocument.save(path: str | Path)
```

現在のモデルを別名の新規ファイルへ保存する。

対応範囲・拒否条件：既存出力と不正保存値を拒否。原本、未確認診断、未許可ヘッダー直接編集、未解決参照等を拒否。strictは設定込みモデルを拒否。rebro_schema0と古い版（v230/v300/v351/v420）は設定込み読取りも無編集なら可、モデル全欄と宣言の検証/全バイト一致を経た別名保存だけで編集と版の変換を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L103)。

```python
cad.save('new_output.jww')
```

### `JwwDocument.__init__`

```python
JwwDocument()
```

確認済みテンプレートから新規図面を用意する。

対応範囲・拒否条件：テンプレートハッシュ/設定6件/名称表/本文の不一致を拒否。任意ヘッダーの新規生成ではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L26)。

```python
new = JwwDocument()
```

### `JwwDocument.save`

```python
JwwDocument.save(path)
```

現在のモデルを別名の新規ファイルへ保存する。

対応範囲・拒否条件：既存出力と不正保存値を拒否。新規テンプレート保存。番号重複/未解決参照を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L187)。

### `JwwDocument.from_sample`

```python
JwwDocument.from_sample(path)
```

テンプレート互換の既存図面の要素を限定Writerへコピーする。

対応範囲・拒否条件：v700・診断なし・参照解決済み・確認済み名称布局/要素型のテンプレート互換図面のみ。from_line_sampleは非LINE拒否。from_cad_documentは設定込み/原本と異なるヘッダー/入れ子等を拒否。原ヘッダー保持保存ではない。 原本文全バイト往復/読み込み中無変更を確認。日時を保持し、同梱画像や保存時再計算と異なる定義参照状態はコピー拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L208)。

### `JwwDocument.from_cad_document`

```python
JwwDocument.from_cad_document(document)
```

テンプレート互換の共通モデルを限定Writerへコピーする。

対応範囲・拒否条件：v700・診断なし・参照解決済み・確認済み名称布局/要素型のテンプレート互換図面のみ。from_line_sampleは非LINE拒否。from_cad_documentは設定込み/原本と異なるヘッダー/入れ子等を拒否。原ヘッダー保持保存ではない。 原本文全バイト往復/読み込み中無変更を確認。日時を保持し、同梱画像や保存時再計算と異なる定義参照状態はコピー拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L345)。

### `JwwDocument.open`

```python
JwwDocument.open(path)
```

テンプレート互換の既存図面の要素を限定Writerへコピーする。

対応範囲・拒否条件：v700・診断なし・参照解決済み・確認済み名称布局/要素型のテンプレート互換図面のみ。from_line_sampleは非LINE拒否。from_cad_documentは設定込み/原本と異なるヘッダー/入れ子等を拒否。原ヘッダー保持保存ではない。 原本文全バイト往復/読み込み中無変更を確認。日時を保持し、同梱画像や保存時再計算と異なる定義参照状態はコピー拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L380)。

### `JwwDocument.from_line_sample`

```python
JwwDocument.from_line_sample(path)
```

LINEだけのテンプレート互換図面をコピーする旧互換入口。

対応範囲・拒否条件：v700・診断なし・参照解決済み・確認済み名称布局/要素型のテンプレート互換図面のみ。from_line_sampleは非LINE拒否。from_cad_documentは設定込み/原本と異なるヘッダー/入れ子等を拒否。原ヘッダー保持保存ではない。 原本文全バイト往復/読み込み中無変更を確認。日時を保持し、同梱画像や保存時再計算と異なる定義参照状態はコピー拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L385)。

### `LegacyDocument.__init__`

```python
LegacyDocument(path)
```

旧版基本図面をCP932保存用に読み込む。

対応範囲・拒否条件：v600・ブロックなし・基本6種類・診断なしだけ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L13)。

### `LegacyDocument.open`

```python
LegacyDocument.open(path)
```

既存図面を読み、要素と保存用の原情報を保持する。

対応範囲・拒否条件：v600・ブロックなし・LINE/CIRCLE/ARC/POINT/TEXT/SOLID・診断なしだけ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L37)。

### `LegacyDocument.save`

```python
LegacyDocument.save(path)
```

現在のモデルを別名の新規ファイルへ保存する。

対応範囲・拒否条件：既存出力と不正保存値を拒否。CP932のみ、版変換/ヘッダー編集はしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L61)。

### `safe_edit.save_checked`

```python
safe_edit.save_checked(cad, before, source_sha256, output, *, approved_plan_sha256=None, alignment_results=(), import_results=(), workflow_plan=None)
```

別名保存し全公開欄を読み直し、差分JSONと入力/出力ハッシュを記録する。

対応範囲・拒否条件：入力ハッシュ・正常な編集前snapshot必須。workflow_planはschema4の設定/計画/出力と全群の監査を保存前後に検査して記録。上書き・保存不一致を拒否。単独呼出しでも利用者承認は別途必要。不一致では新規生成ファイルが残る場合がある。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L56)。

### `write_schema_normalization_plan`

```python
write_schema_normalization_plan(sources, output_dir, plan_path, *, opening_settings)
```

対象と不要の全入力/SHA/宣言変更/設定を固定した専用schema6計画を新規保存する。

対応範囲・拒否条件：opening_settings必須、normalizeの明示指定と生設定一致。全件中止のみ、新規出力フォルダ。最大256件/各256MiB/合計512MiB/JSON8MiB、衝突/リンク/未知を拒否。図面出力なし。 詳細docs/schema_normalization.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/normalization.py#L128)。

### `execute_schema_normalization_plan`

```python
execute_schema_normalization_plan(plan_path, *, approved_sha256)
```

承認SHAを検証し、schema WORDだけを変更した全出力をまとめて確定する。

対応範囲・拒否条件：schema6のみ。入力/不要のSHA/分類を再検査。設定は計画snapshot。標準図面は出力なし、全件不要ならフォルダなし。Windows同一親/置換禁止。失敗はNormalizationExecutionError.result、確定前は一時領域を保持。 詳細docs/schema_normalization.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/normalization.py#L205)。

## 読取り・検索

### `CadDocument.get_sxf_colors`

```python
CadDocument.get_sxf_colors(*, include_unnamed=False)
```

原ヘッダーのSXF色名・番号・表示/印刷RGB・生幅・点半径を読む。

対応範囲・拒否条件：観測済みJWW420/600/700原ヘッダー。v420より前の版にはSXFの表がなく、空の一覧を返す。include_unnamedはbool、既定Falseで名前付き非予約行のみ、Trueで予約/未使用を含む色257/線種33行。表示/印刷色と生幅を区別し、定義は作成せず編集許可も付与しない。ヘッダー境界不一致・切断・非有限設定・区間数10超を拒否。返り値は独立コピー。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L118)。

### `CadDocument.get_sxf_linetypes`

```python
CadDocument.get_sxf_linetypes(*, include_unnamed=False)
```

原ヘッダーのSXF線種名・番号・パターン・区間数・生長さを読む。

対応範囲・拒否条件：観測済みJWW420/600/700原ヘッダー。v420より前の版にはSXFの表がなく、空の一覧を返す。include_unnamedはbool、既定Falseで名前付き非予約行のみ、Trueで予約/未使用を含む色257/線種33行。表示/印刷色と生幅を区別し、定義は作成せず編集許可も付与しない。ヘッダー境界不一致・切断・非有限設定・区間数10超を拒否。返り値は独立コピー。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L125)。

### `CadDocument.get_sxf_color`

```python
CadDocument.get_sxf_color(value)
```

SXF色の保存番号または完全一致名から1行を読む。

対応範囲・拒否条件：整数保存番号または非空完全一致名。bool・範囲外・不存在名・同名複数を拒否。SXF名redと標準色の赤を混同しない。予約/無名の行を番号で読めても編集許可ではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L132)。

### `CadDocument.get_sxf_linetype`

```python
CadDocument.get_sxf_linetype(value)
```

SXF線種の保存番号または完全一致名から1行を読む。

対応範囲・拒否条件：整数保存番号または非空完全一致名。bool・範囲外・不存在名・同名複数を拒否。SXF名redと標準色の赤を混同しない。予約/無名の行を番号で読めても編集許可ではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L137)。

### `CadDocument.find_entities`

```python
CadDocument.find_entities(*, layer=None, layer_group=None, entity_type=None, block_name=None, text=None, rect=None, units='paper', rect_mode='anchor', color=None, linetype=None, query=None)
```

既存条件と一覧OR/JSON条件で図面直下の現在の公開番号tupleを検索する。

対応範囲・拒否条件：従来スカラー条件は互換維持。種類/群/層/色/線種/保存ブロック名は一覧OR、引数間/queryはAND。queryはsearch_queries.mdのJSON条件、未判定時は例外。定義内は対象外、非表示は既定で含む。SXF名は定義済み完全一致だけ。TEXT/POINT/円ソリッドの別用途の欄を線種とみなさない。空一覧・不正条件を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L213)。

```python
ids = cad.find_entities(entity_type='LINE', layer=2)
```

### `CadDocument.search_entities`

```python
CadDocument.search_entities(query, *, scope='drawing', limits=None)
```

JSON論理式・文字/数値/flag/方向/状態で読み取り検索する。normalizationで承認済み文字同一視を明示でき、規則/表SHA・一致理由を返す（docs/text_equivalence.md）。

対応範囲・拒否条件：queryはall/any/notと名前付き葉だけ。scope drawing既定、definitions/drawing_and_definitionsは保存定義を1回ずつ読み、別識別子/ローカル紙面mmだけ。未判定はcomplete=false、timeoutは部分結果なしで例外。length/radiusの単位必須、楕円は未判定。flag_bitsは外側uint16の全set/clearで意味を一般化しない。line_angleは+X反時計回り[0,180)・端点反転同一・deg/radと許容必須。状態は群/層の保存値0..3。regexは子プロセス5秒既定/最大30秒。固定/時間制限と規則版を返す。詳細はsearch_queries.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L222)。

### `CadDocument.pen_settings`

```python
CadDocument.pen_settings()
```

線色ごとの画面とプリンタ出力の設定を読む（Issue #120）。読むだけ。

返す値：`line_colors`（線色1〜8ごとに`screen_width`・`printer_color`・`printer_width`・`printer_point_radius`）、`printer_gray_color`（プリンタ出力の［グレー］＝表示のみレイヤの色）、`screen_background_color`（画面の背景の色）、`screen_gray_color`（画面の［グレー］の色）、`width_unit`。色は`red`・`green`・`blue`と、もとの数`value`（赤＋緑×256＋青×65536）の辞書。`printer_width`の単位は、`width_unit`が`hundredth_mm`なら1/100 mm、`dot`ならドット。`hundredth_mm`は、Jw_cadの［線幅を1/100mm単位とする］のチェックがオンのときと、オフで「線描画の最大幅」の欄が-100（1/N mmのN=100）のとき。チェックの状態そのものは返さない。mmに直した値は返さない（ドットの換算は確かめていないため）。`screen_width`（画面の線幅）と`printer_point_radius`（プリンタ出力の点の半径）は、Jw_cadの［基本設定］の欄の値そのままで、単位は確かめていない（`width_unit`は、`printer_width`だけに掛かる）。点の半径は、Jw_cadで「実点を指定半径でプリンタ出力」のチェックがあるときに使われる値で、そのチェックの状態は返さない。

対応範囲・拒否条件：v700の図面だけ（v600と古い版は`ValueError`）。ファイルから開いた図面だけ（ファイルの無い図面は`ValueError`）。線描画の最大幅（ヘッダーの値）が-201〜-300・-401〜-500・-100なら1/100 mm、0か正ならドットとする（Issue #137）。-201〜-300と-401〜-500は、公式の説明でチェックがオンのときの値（切り替える前の最大幅が正なら-(その値+200)、負なら-(その絶対値+400)）で、Jw_cadの見本で-250・-300・-450・-500を確かめた。-100は、チェックがオフで、欄に1/N mmのN=100を入れたときの値（値の書かれ方は見本で確かめ、単位が1/100 mmであることは、その後にチェックをオンにした見本の線幅の変わり方から読んだ）。ドットは、見本では100だけを確かめた（0と、ほかの正の値は、#120からの扱いで、ezjwwも同じに読む）。-1〜-99（チェックがオフで1/N mm、Nが100でない。手元の図面にある-13など）は、返す形を決めていないので、その値とN（例：`1/N mm (N=13)`）を理由の文に入れて`ValueError`で拒否する。-101〜-200、-301〜-400、-501以下は拒否する（-101（Ver.6.00より前の形式）と-400（切り替える前の最大幅が0のとき）は公式の説明に出てくるが、見本で確かめていない。ほかは公式の説明の範囲の外）。この拒否は`pen_settings()`だけのもので、図面は今までどおり開いて読み書きできる。ヘッダーの値は、JWFの`S_COMM_2`の②と同じ数ではない（チェックがオンなら②は-100のままで、ヘッダーは-300・-500など）。開いた時点のファイルの値を返し、jwwkitの編集では変わらない（jwwkitにはこの値を変える機能がない）。開いた後にファイルが変わっていれば拒否する。jwwkitが自分でヘッダーから読んだ値のうち、返す値を、ezjwwの値と照合し、合わなければ拒否する（返さない値は照合しない。ezjwwはプリンタ出力の色の上の位を落として返すため、返さない0番に上の位が立った図面でも返せるように）。値の意味は、Jw_cad 10.03.6で1か所ずつ変えて保存した見本と、所有者が手で作った見本で確かめた（VERIFICATION.mdの35。線幅の単位の-250・-450・-500・-100の見本は見本作りが作り、所有者の手の見本との比べは、所有者の判断で省いた）。確かめていない値（プリンタ出力の0番、9番の線幅と点の半径、画面の色の1〜8番、画面の線幅の0番と9番、線描画の最大幅そのもの、印刷のdpi、実点を指定半径で出力するかのチェック、SXFの拡張の色）は返さない。上の位（赤・緑・青のほか）が0でない色の値は、確かめていないので拒否する。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L325)。

### `CadDocument.get_text_preset`

```python
CadDocument.get_text_preset(text_type: int)
```

原図面の文字種の幅・高さ・間隔・色を読む。フォント設定は含まない。

対応範囲・拒否条件：文字種1～10の整数だけ。設定位置を確認済みの原ヘッダーから読み、フォントは返さない。古い版（v230/v300/v351/v420）も、ヘッダー末尾の同じ並びから読む（公開の見本でv700と同じ値を確認）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L341)。

### `CadDocument.get_layer_name`

```python
CadDocument.get_layer_name(layer_group, layer)
```

編集後のレイヤ保存名を読む。空名を表示用仮名に置き換えない。

対応範囲・拒否条件：層/群0～15、名称は文字列。CadDocumentは原CString符号化を保持し、表現できない名称は拒否。空/不完全CP932保存名は読取り時に補完しない。未知のヘッダー状態は編集しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L422)。

### `CadDocument.get_group_name`

```python
CadDocument.get_group_name(layer_group)
```

編集後の層群保存名を読む。空名を表示用仮名に置き換えない。

対応範囲・拒否条件：層/群0～15、名称は文字列。CadDocumentは原CString符号化を保持し、表現できない名称は拒否。空/不完全CP932保存名は読取り時に補完しない。未知のヘッダー状態は編集しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L427)。

### `CadDocument.get_group_state`

```python
CadDocument.get_group_state(layer_group)
```

層群の保存状態と表示・編集可・書込み選択の判定を独立辞書で読む。

対応範囲・拒否条件：観測済みv600/v700。群/層0～15、bool拒否。raw_valueは0非表示・1表示のみ・2編集可・3書込み選択。返り値は独立辞書。層のselected_for_writingは各群内の選択で、親群が非書込みなら現在の全図面書込み先を意味しない。effective_visible/effective_editableは群と層の状態だけの合成で、保護設定等の追加制限を保証しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L431)。

### `CadDocument.snapshot_group`

```python
CadDocument.snapshot_group(layer_group)
```

群の全保存要素・保存順序・群/層の全欄・参照定義閉包をSHA付きで捕捉する。

対応範囲・拒否条件：観測済みv600/v700の保存可能なモデルだけ。群0～15、bool拒否。全保存根要素（設定TEXTも含む）、順序/重複数、群/層の状態・保護・名称CString/縮尺、参照定義の全欄/日時と共有・入れ子閉包を厳密照合する。内包要素/定義の参照群ヘッダー・共通設定TEXT・共通ヘッダーも比較するため、未解析共通設定やGUIの保存表現変化も差とする。絶対アーカイブ番号は比較しない。無関係な群や未参照定義の変更は影響しない。画像依存群/循環・深いグラフ/未解決参照/改変snapshotのSHA不一致は理由付き拒否。差を正規化せず、差がある場合はpassed=False。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L436)。

### `CadDocument.audit_group_unchanged`

```python
CadDocument.audit_group_unchanged(layer_group, before)
```

保存済みスナップショットと厳密照合し、差分全欄と合否を返す。

対応範囲・拒否条件：観測済みv600/v700の保存可能なモデルだけ。群0～15、bool拒否。全保存根要素（設定TEXTも含む）、順序/重複数、群/層の状態・保護・名称CString/縮尺、参照定義の全欄/日時と共有・入れ子閉包を厳密照合する。内包要素/定義の参照群ヘッダー・共通設定TEXT・共通ヘッダーも比較するため、未解析共通設定やGUIの保存表現変化も差とする。絶対アーカイブ番号は比較しない。無関係な群や未参照定義の変更は影響しない。画像依存群/循環・深いグラフ/未解決参照/改変snapshotのSHA不一致は理由付き拒否。差を正規化せず、差がある場合はpassed=False。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L441)。

### `CadDocument.get_layer_state`

```python
CadDocument.get_layer_state(layer_group, layer)
```

レイヤの保存状態と、親群の表示・編集状態を合成した有効状態を読む。

対応範囲・拒否条件：観測済みv600/v700。群/層0～15、bool拒否。raw_valueは0非表示・1表示のみ・2編集可・3書込み選択。返り値は独立辞書。層のselected_for_writingは各群内の選択で、親群が非書込みなら現在の全図面書込み先を意味しない。effective_visible/effective_editableは群と層の状態だけの合成で、保護設定等の追加制限を保証しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L446)。

### `JwwDocument.layer_groups`

```python
JwwDocument.layer_groups
```

新規図面の表示用16層群情報を独立コピーで返す。

対応範囲・拒否条件：16層群の独立コピー。空名を既定表示名に補完する表示用情報で、CadDocumentの保存名getterとは異なる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L56)。

### `LegacyDocument.header`

```python
LegacyDocument.header
```

原図面の読取りヘッダーを独立コピーで返す。

対応範囲・拒否条件：独立コピー、返却値の直接変更は元モデルに反映しない。LegacyDocumentの読込範囲に限定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L41)。

### `LegacyDocument.entities`

```python
LegacyDocument.entities
```

旧版図面の全生要素を独立コピーで返す。

対応範囲・拒否条件：独立コピー、返却値の直接変更は元モデルに反映しない。LegacyDocumentの読込範囲に限定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L45)。

### `safe_edit.file_sha256`

```python
safe_edit.file_sha256(path)
```

ファイルを読取りSHA256を返す。

対応範囲・拒否条件：入力を変更しない。存在しない/読めないファイルは例外。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L19)。

### `safe_edit.entity_view`

```python
safe_edit.entity_view(entity)
```

現在の要素型・属性・幾何のコピーを返す。

対応範囲・拒否条件：geometry_paper_mmは紙面座標。編集前rawではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L29)。

### `safe_edit.snapshot`

```python
safe_edit.snapshot(cad)
```

全公開要素・定義内欄・名称・縮尺のスナップショットを返す。

対応範囲・拒否条件：完全内部バイトの監査ではない。保存用の正常CadDocumentを使用。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L33)。

```python
before = snapshot(cad)
```

### `read_records`

```python
read_records(path, *, schema_profile='strict', allow_invalid_text=False, allow_unverified_point_styles=False)
```

既知JWWの全生要素・定義・本文情報を読み込む。

対応範囲・拒否条件：strict既定。明示schema_profile="rebro_schema0"はschema0のv600のSen/Enko/Moji/Ten/Solid/Block/List（要素は線・円・弧・文字・点・ソリッド・ブロック）、v700のSen/Enko/Moji/Ten/Solid/Block/List/Sunpou（加えて円のソリッド・寸法）で宣言の順序/値も返す（点は仮点でない線種1か、記号の欄のある線種100。ソリッドは線種1、円のソリッドは線種101で、どちらもRGB指定なしの形だけ。ブロック定義の中も同じ。#174でv600の点・ソリッド・ブロックと、v700のブロック・寸法・線種100の点を、手元の図面78件でのjwwkitとezjwwの一致と損失のない書き直しを根拠に足した。VERIFICATION.mdの49）。schemaの正規化（normalize）は、今までどおり#36の範囲（v600のSen/Enko/Moji、v700は加えてTen/Solid、点は線種1、定義なし）だけを扱う。strictはクラスの版がファイルの版と同じ宣言（v230/v300/v351/v600/v700）と、観測済みの組（ファイルの版600・230・300・351・420でクラスの版700。宣言がすべて700のときだけ）と、古い版で手元の図面に観測した組（（420,0）（420,1）（420,230）（420,310）（300,1）（351,1）（230,65535）（420,420）。宣言がすべて同じ値のときだけ）を受け付け、結果のclass_schemaに宣言の版を返す。古い版のヘッダーは公式の説明の区間の表で読み、420未満にはSXFの色名・線種名がない（空の一覧）。（420,700）の根拠は見本1件だけ。600と700の混在は拒否。混在・他クラス・画像は拒否。未知クラス/末尾、切断、64bit/非正規/上限超の個数と未知参照を拒否。65535以上はWORDマーカー+DWORD（古い版では（230,700）と（420,0）と（420,420）と（420,230）（参照の番号32769から先をすべて0x7fff+DWORDで書く、長い参照の形のときだけ。結果のreference_formに"map_count"を返す。ほかの番号での切り替えと、切り替えの後の短い参照は拒否。CadDocument.openの項）だけ）。65535未満をWORDマーカー+DWORDで書く個数は、ファイルの版700・クラスの版700の図面でだけ受け付け、並びの種類（図面直下・定義の並び・定義の中）ごとの書き方を結果のcount_formsに返す（その書き方の図面だけ。定義の中の並びは、定義どうしで同じ書き方のときだけ受け付け、混在は拒否）。それ以外の非正規の個数は拒否し、拒否の文に受け付ける組を示す。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/archive.py#L286)。

### `read_records_bytes`

```python
read_records_bytes(data, *, schema_profile='strict', allow_invalid_text=False, allow_unverified_point_styles=False)
```

既知JWWの全生要素・定義・本文情報をbytesから読み込む。

対応範囲・拒否条件：strict既定。明示schema_profile="rebro_schema0"はschema0のv600のSen/Enko/Moji/Ten/Solid/Block/List（要素は線・円・弧・文字・点・ソリッド・ブロック）、v700のSen/Enko/Moji/Ten/Solid/Block/List/Sunpou（加えて円のソリッド・寸法）で宣言の順序/値も返す（点は仮点でない線種1か、記号の欄のある線種100。ソリッドは線種1、円のソリッドは線種101で、どちらもRGB指定なしの形だけ。ブロック定義の中も同じ。#174でv600の点・ソリッド・ブロックと、v700のブロック・寸法・線種100の点を、手元の図面78件でのjwwkitとezjwwの一致と損失のない書き直しを根拠に足した。VERIFICATION.mdの49）。schemaの正規化（normalize）は、今までどおり#36の範囲（v600のSen/Enko/Moji、v700は加えてTen/Solid、点は線種1、定義なし）だけを扱う。strictはクラスの版がファイルの版と同じ宣言（v230/v300/v351/v600/v700）と、観測済みの組（ファイルの版600・230・300・351・420でクラスの版700。宣言がすべて700のときだけ）と、古い版で手元の図面に観測した組（（420,0）（420,1）（420,230）（420,310）（300,1）（351,1）（230,65535）（420,420）。宣言がすべて同じ値のときだけ）を受け付け、結果のclass_schemaに宣言の版を返す。古い版のヘッダーは公式の説明の区間の表で読み、420未満にはSXFの色名・線種名がない（空の一覧）。（420,700）の根拠は見本1件だけ。600と700の混在は拒否。混在・他クラス・画像は拒否。未知クラス/末尾、切断、64bit/非正規/上限超の個数と未知参照を拒否。65535以上はWORDマーカー+DWORD（古い版では（230,700）と（420,0）と（420,420）と（420,230）（参照の番号32769から先をすべて0x7fff+DWORDで書く、長い参照の形のときだけ。結果のreference_formに"map_count"を返す。ほかの番号での切り替えと、切り替えの後の短い参照は拒否。CadDocument.openの項）だけ）。65535未満をWORDマーカー+DWORDで書く個数は、ファイルの版700・クラスの版700の図面でだけ受け付け、並びの種類（図面直下・定義の並び・定義の中）ごとの書き方を結果のcount_formsに返す（その書き方の図面だけ。定義の中の並びは、定義どうしで同じ書き方のときだけ受け付け、混在は拒否）。それ以外の非正規の個数は拒否し、拒否の文に受け付ける組を示す。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/archive.py#L293)。

### `read_document`

```python
read_document(path, *, schema_profile='strict', allow_truncated=False, allow_invalid_text=False, allow_unverified_point_styles=False)
```

標準Readerと生本文Readerを照合し、文字・寸法属性を補完する。

対応範囲・拒否条件：strict既定、schema0等のクラススキーマ違反は拒否（観測済みの組のv600・クラスの版700と、古い版の観測済みの組は受け付け、混在は拒否）。ezjwwが要素を0個で返しjwwkitが読めた場合（`ezjww returned no elements`）と、ezjwwがブロック定義を0個で返しjwwkitが1個以上読めた場合（`ezjww returned no block definitions`）は、照合できないので理由を示して拒否。ezjwwが定義の一覧を最後まで読めなかった場合（診断`BLOCK_LIST_TRUNCATED`）は、照合の前にも、strictの下の限定フォールバックの前にも、途中までの定義を返さずに`RecordError`（`Block definition list truncated`）で拒否する（#117。jwwkitが読めなかったときは、その理由を文に添え、元の例外を`__cause__`に残す）。要素の一覧（診断`ENTITY_LIST_TRUNCATED`、`Entity list truncated`）と、v700の同梱の画像の区間（診断`IMAGE_LIST_TRUNCATED`、ezjwwでは重さwarning、`Image list truncated`）を最後まで読めなかった場合も、同じ所・同じ形で拒否する（#124。前は限定フォールバックで、途中までの結果を診断付きで返していた）。2つ以上あるときは、要素、定義、画像の順で最初のものの理由で拒否する。ただし、jwwkit自身の読取りがクラスの版の理由（`Unsupported class schema`）で止まるときと、strict以外（`rebro_schema0`）で止まるときは、今までどおりjwwkitの理由で拒否する。明示schema_profile="rebro_schema0"は観測済みのクラス（v600は7クラス、v700は寸法を加えた8クラス。形はread_recordsの項）と形に限定、失敗時のフォールバックなし。それ以外のstrict本文読込み失敗では、ezjwwの結果を照合せずに返す（限定フォールバック）。そのときは、文字の有無に関係なくいつも診断を付ける（文字・寸法があるときは今までどおり`Exact text/embedded attributes unverified: <理由>`、ないときは`jwwkit could not verify the drawing: <理由>`。#127。前は文字のない図面に診断が付かなかった）。ただし、jwwkit自身の読取りが記録の途中でファイルの終わりに来て止まった図面（ファイルが途中で終わっている）は、返さずに`RecordError`（`File truncated: jwwkit could not read the file to the end (<jwwkitの理由>), so the drawing is refused`）で拒否し、元の例外を`__cause__`に残す（#127。上の3つの切断の診断があるときは、そちらの理由が先）。jwwkit自身の読取りが個数の確かめ（要素の一覧・定義の中の要素の一覧の`Sequence count exceeds remaining record-tag capacity`、同梱の画像の枚数の`image count exceeds the remaining bytes`）で止まった図面も、返さずに`RecordError`（`Count exceeds the bytes left (<jwwkitの理由>): the file may be cut just after a count, or jwwkit may not know how this count is written, so the drawing is refused; …`）で拒否し、元の例外を`__cause__`に残す（#132。前は、定義の中の個数の直後で切れた図面で、最後の定義を要素が欠けたまま返していた。切れているのか、jwwkitが知らない個数の書き方なのかは見分けられない。読めた分が要るときは`allow_truncated=True`を渡す）。診断は安全な編集保存を保証しない。

CP932 にない文字（`allow_invalid_text=True`、#170）：既定（`False`）では、今までどおり、要素の文字（文字・寸法の文字・ブロック定義の名前）に CP932 で読めないバイトの並びがある図面を、jwwkit の読取りで止めて扱う（`CadDocument.open` は `RecordError` で拒否、`read_document` は照合しない限定の読取り）。`True` を渡したときだけ、その並びを 1 つずつ U+FFFD に置き換えて読み、ezjww の文字と同じであることを確かめる（違えば `RecordError`（`Replaced text differs from ezjww`））。別の字に推測で直さない。ヘッダーの文字は今までどおり生のバイトのまま持つ。置き換えた所は、結果の `invalid_text`（1 か所ずつ、`where`（`entities`・`block_defs`）、`index`、`entity`（定義の中の番号、なければ `None`）、`part`（寸法の文字なら `text`）、`field`、`char_index`、`bytes`（元のバイトの 16 進））と、`diagnostics` の文（`Invalid text replaced (allow_invalid_text): …`）に出す。`CadDocument.open(..., allow_invalid_text=True)` で、置き換えがあった図面は、無編集でも保存を拒否し、編集も拒否する（文字が元と変わるため）。置き換えのない図面では、結果は既定と同じ。`index`・`entity`・`char_index` は 0 から数える。2 バイトで 1 字の並びが読めないときは、1 バイト目だけが U+FFFD になり、2 バイト目は別の 1 字として残ることがある（ezjww と同じ読み方。`bytes` は U+FFFD にした分だけ）。置き換えのすぐ後の字は、元の図面の字と決めつけない。`read_document` では `allow_truncated` と一緒に渡せる。`True` でも、jwwkit の読取りがほかの理由で止まって照合しない限定の読取りになったときは、ezjww の文字をそのまま返し、`invalid_text` と置き換えの診断は付かない（限定の読取りの診断だけが付く）。

意味の分からない点の線種（`allow_unverified_point_styles=True`、#174）：既定（`False`）では、今までどおり、点の線種が1・100（252未満は0・1）でない図面を拒否する（`CadDocument.open`・`read_records`は`RecordError`（`Unsupported point style`）。strictの`read_document`は拒否ではなく、ezjwwの結果を照合せずに返す限定の読取りになり、`unverified_points`は付かない）。`True` を渡したときだけ、線種 2・5・31・49（手元の図面で見つかった値）の点を、コードの欄のない点として読む（ezjwwと同じ読み方）。線種の意味は確かめていない。その点の場所（図面直下の要素の番号（`read_document`の`entities`の番号）か、ブロック定義の番号と定義の中の要素の番号。0から数える）と値を結果の `unverified_points` に、1点ずつ診断（`Unverified point style`）に出す。そのような点があった図面は、無編集でも保存できず、編集もできない（`ValueError`）。寸法の中の補助点も同じに読み、`unverified_points`の`part`（`aux_points[k]`、寸法の外の点は`None`）と診断（`dimension aux_points[k]`）に出す（手元の図面1件にあった。#175）。ほかの値は、渡しても拒否する。そのような点がない図面では、結果は既定と同じ。`allow_invalid_text`・`rebro_schema0` と一緒に使える。`bool` でない値は `TypeError`。`allow_invalid_text=True` で置き換えた文字をezjwwと比べるときは、文字の終わりの 0x00 を除いて比べる（ezjwwはどの文字でも終わりの 0x00 を取り除くため。jwwkitは図面のバイトのとおりに 0x00 を残す）。

途中で切れた図面の、読めた分（`allow_truncated=True`、#130）：既定（`False`）では、上のとおり、途中で終わっている図面（`File truncated`）、個数の確かめで止まった図面（`Count exceeds the bytes left`）と、ezjwwが一覧を最後まで読めなかった図面（`Entity list truncated`など）を拒否する。`allow_truncated=True`を渡したときだけ、jwwkitの読取りがファイルの終わりで止まった図面について、jwwkitが最後まで読み切り、ezjwwの結果と照合して一致した記録（要素・ブロック定義。返すのはjwwkitの記録）だけを返す。途中で切れた記録（定義の中の要素を含む）は返さない。ezjwwの結果をそのままは返さない（末尾の近くで切れた図面で、最後の定義を、要素が欠けたまま診断なしで返すことがあるため）。このときの結果には、いつも`truncated`（真・偽・`None`）と`truncated_at`（切れていなければ`None`）を付ける。`truncated_at`は`reason`（`file_end`：ファイルの終わりで止まった、`count_check`：個数が残りの大きさを超えた。後者は切れていない図面のこともある）、`stopped_in`（`entities`・`block_defs`・`images`のどれで止まったか）、`offset`（止まったバイトの位置）、`file_bytes`、`entities`・`block_defs`（返した数）、`images`（読み切った同梱の画像の数。結果に画像は入らない）、`dropped_partial`（要素か定義の一覧の中で、始まった記録が途中で切れて、返さなかったか。画像で止まったときは偽）。`diagnostics`にも文を足す（`reason`が`file_end`なら`File truncated: …`、`count_check`なら`Count exceeds the bytes left: …`で始まる。見分けには`truncated`と`truncated_at`を使う）。ezjwwの診断（切断の診断を含む）は、そのまま残す（返さなかった記録を指すものもある）。見分けは#127と同じく「jwwkitが残りのバイトより長く読もうとした」ことなので、ファイルは切れていなくても長さの欄が壊れた図面も、`truncated`が真で頭の部分が返る。`entity_counts`・`block_def_names`・`validation`・`metadata_settings`は、返した記録から数え直す。参照する定義が読めていないブロックの参照は返し、`validation`の`has_unresolved`と`unresolved_def_numbers`で示す。`allow_truncated=True`でも、ヘッダーの中で切れた図面（`File truncated in the header`）、ezjww自身が読めない図面、クラスの版の理由、strict以外の読み方、ezjwwが返した記録の数が合わない図面（要素の一覧の数がjwwkitの読み切った数と違う、定義の一覧で止まったときに定義がjwwkitより少ないか2つ以上多い・それ以外のときに定義の数が違う、止まった一覧より後の一覧を返した）・照合が合わない図面は拒否する。jwwkitが個数の確かめ（要素の一覧・定義の中の要素の一覧の`Sequence count exceeds remaining record-tag capacity`、同梱の画像の枚数の`image count exceeds the remaining bytes`）で止まった図面も、個数の欄の直後で切れた図面と見分けられないので、同じく読み切って照合した分を返し`truncated`を真にする（数の書き方を知らずに止まった完全な図面も、頭の部分だけが返ることがある）。jwwkitがそれ以外の理由で止まった図面は、既定と同じ限定フォールバック（いつも診断）で、照合していないので`truncated`は`None`（分からない）。`truncated`が偽なのは、jwwkitが最後まで読み切った図面だけ。使う場面：元のファイルがもう無いときに、残った中身を取り出す。使ってはいけない場面：結果が図面の全部だと決めつける、編集や保存の元にする（`CadDocument.open`は今までどおり拒否する）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/archive.py#L708)。

### `jwf_setting_catalog`

```python
jwf_setting_catalog()
```

認識するJWFキー230件について、各項目の名前（`name`）と保存区分（`storage`）を返す。

対応範囲・拒否条件：設定値の既定値や適用結果は返さない。保存欄との対応が未確認の場合は `unresolved` を返す。区分の意味は[JWFのキー一覧](jwf_key_catalog.md)を参照。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L10)。

### `JwfSetting.values`

```python
JwfSetting.values()
```

原値をJWFの空白/カンマ/フォント構文に沿って文字列欄へ分ける。

対応範囲・拒否条件：不完全文字拒否。名前の空欄保持、フォント先頭引用符以降は全文保持。数値の基数は推測しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L39)。

### `JwfSetting.number`

```python
JwfSetting.number(index, *, base=10)
```

0始まり欄を明示の10進/16進で数値取得する。

対応範囲・拒否条件：非有限・不正数値・負index/bool・未確認基数を拒否。範囲/桁内フラグの有効性までは一般検証しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L53)。

### `JwfDocument.open`

```python
JwfDocument.open(path, *, encoding='cp932', errors='strict')
```

JWFを指定文字コードで読み、設定の宣言と診断を取得する。

対応範囲・拒否条件：CP932既定/strict。不完全CP932は明示errors=preserveで生値保持し、当該値の解釈を拒否。UTFは明示指定の検査のみでJw側受入れ保証ではない。END以降非活性、未記載は既定値にしない。適用/保存なし。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L79)。

```python
from jwwkit import JwfDocument
config = JwfDocument.open('settings.jwf')
```

### `JwfDocument.get`

```python
JwfDocument.get(name, *, include_inactive=False)
```

キー名に完全一致する設定レコードを返す。

対応範囲・拒否条件：未記載/END以降はKeyError、重複はValueError。include_inactiveは説明行の検査用。不正文字はvalues/numberで拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L121)。

### `JwfDocument.summary`

```python
JwfDocument.summary()
```

AI向けに宣言一覧・診断・入力SHAを返す。

対応範囲・拒否条件：実行中Jwの有効設定ではない。業務名/パスを含み得るのでローカル限定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L128)。

### `JwfDocument.diff`

```python
JwfDocument.diff(other, *, include_inactive=False)
```

2つのJWFの宣言値・片方のみ・重複・文字異常を一覧にする。

対応範囲・拒否条件：空白区切りを除いた字句比較。1と1.0等を同じ有効値と推測しない。未記載は未指定、include_inactiveは非活性の説明例も含む明示指定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L135)。

### `JwfDocument.compare_drawing`

```python
JwfDocument.compare_drawing(document)
```

確認済みのJWF欄とJWW保存値を比較し、他は比較不能/未確定として返す。

対応範囲・拒否条件：文字種幅/高さ/間隔/色、16群縮尺、名称、標準表示RGBだけの対応。幅/印刷色/未知ビット等は推測しない。0縮尺/空名は無変更条件、適用順/保護/占有群は注記。環境や図面を変更しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/jwf.py#L154)。

### `list_line_symbol_files`

```python
list_line_symbol_files(folder)
```

フォルダの中の線記号変形のデータ（`JW_OPT4.DAT`、`JW_OPT4B.DAT`〜`JW_OPT4Z.DAT`）のパスを、A〜Z の順に返す。

対応範囲・拒否条件：下のフォルダは探さない。ほかの名前のファイルは返さない。大文字・小文字だけが違う同じ文字のファイルが 2 つあれば拒否。詳しくは[線記号変形のデータを読む](line_symbol_data.md)。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/line_symbol.py#L189)。

### `LineSymbolFile.open`

```python
LineSymbolFile.open(path)
```

線記号変形のデータ 1 ファイルを読み、グループ・記号・行の一覧を返す。読むだけで、書き換えない。

対応範囲・拒否条件：Jw_cad が読まない名前、16 MiB を超えるファイル、シフト JIS（cp932）として読めないバイトは拒否。説明（Jw_cad に付いてくる「データの説明」§1〜§10）にない書き方の記号は、`reasons` に理由を入れて「読めない」として返す。データ数と記号の数が違うグループは `count_differs` を真にする。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/line_symbol.py#L130)。

### `LineSymbolFile.summary`

```python
LineSymbolFile.summary()
```

グループ・記号・読めた記号・読めない記号（理由ごと）・行の種類ごとの件数だけを返す。データ名・文字・座標は含めない。

対応範囲・拒否条件：数えるだけ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/line_symbol.py#L154)。

### `LineSymbolFile.as_dict`

```python
LineSymbolFile.as_dict()
```

読んだ中身の全部を、JSON にできる辞書で返す。

対応範囲・拒否条件：データ名・文字・座標がそのまま入る。書籍の付録などの著作物を扱うときは、共有に使わない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/line_symbol.py#L172)。

### `draw_line_symbol`

```python
draw_line_symbol(doc, symbol, *, point, line_index=None, angle=0.0, scale=(1.0, 1.0), write=None, font_name='ＭＳ ゴシック', texts=(), scale_point=None, from_end=False, second_line=None)
```

読んだ線記号変形の記号 1 つを、開いた図面に紙の上の mm で描き、`LineSymbolDrawing`（足した要素の番号、切った指示線の番号、次の記号の番号、コマンドの番号）を返す。保存はしない。

対応範囲・拒否条件：所有者が Jw_cad で描いた見本と同じ結果になると確かめた形だけ（例外：マウスで決める倍率の記号の 25006 06 の右中→左中の順の 2 行、左中＋左中、左中・右中の 4 行以上は、見本の行ごとの置き方と聞かれる順（3 行まで）の組み合わせとして描く。指示回数 2 の記号の 01 01 / 101 01 の全円（from_end も）は、指示回数 1 の記号と同じ置き方で描く。見本そのものはない）。指示回数 1、指示線がない記号の 00・01 の線と 00 00・01 01 の全円と 00 00 の楕円・文字と、00 00 の円弧（円弧は角度 0・倍率 1 か、横と縦が違う倍率のときだけ）と、指示線 1 の記号の見本の形の線（101 10・110 10・回さずに属性を写す 100 00 も。左を切る行だけの記号は左の残りだけ。110 01 の線に書いた線色 1〜9・線種はその値、レイヤは指示線）と 01 01・101 01 の全円と 01 01 の文字（円弧のない記号の線は左から右、0 度以上 90 度未満。point は線の上）。指示線 1 の記号の 01 01 の円弧は、Issue #104 の段階7 の見本の形（110 01 と 101 10 で 0 と 3 mm の位置を切り、01 01 の線 5 本と、半径 3・線色線種 0 0 の円弧 1 つ）だけで、円弧の形ごとに見本で確かめた線の角度（0・30・90・180 度）と左右の裏返し (-1, 1)、終点の側から指示した置き方（from_end=True。水平な線だけ）を描く（線 5 本の値は限らず、確かめた回転・裏返しの組み合わせとして描く）。指示線 1 の記号の 00 00 の全円と文字（中中）は、線に合わせて回さずに point から書いた座標の所に置く（倍率 1 だけ）。指示回数 2（指示線 2 の行がない記号）は、line_index の線と、point の位置の点から線に下ろした足に置き、線の向き（from_end=True は逆向き、水平な線だけ）に回す。110 10 の行 1 つ、110 01 と 101 10、110 01 だけ（段階 8 の 3）の切り方で、線・01 01 / 101 01 の全円だけ（100 00 は 110 01 だけの記号のときだけ。傾いた線でも回さないのは sk45 との組み合わせ）、倍率は横・縦とも 1 だけ。色の値のないソリッド a1（01 01、⑦⑧ が 0、レイヤ -1 か -11、B' が 0 0 なら三角。四角は辺 1 が水平で左から右、B' の X が 0 のものだけ。A' の Y が 0 は拒否）は書込みの線色・線種で描く（指示線 1 の記号と指示回数 0、倍率 1 だけ）。2 本の指示線の記号（指示回数 2 で 2xx の行がある記号）は、line_index と point（指示線 1 とその上の点）と second_line=(番号, 点)（指示線 2）で、交点を原点に、指示線 1 の点から交点への向きで描く（110 01 と 202 20 があり、101 10 と 220 02 は両方あるか、101 10 だけか、両方ないか。ほかは 01 01 の線だけ。倍率 1）。段階 8 の 2 つめ（104-s8b・s8c）で、指示線 1 の記号の 01 00 の円、0 度の線（30 度の線は下の 104-s8e）での文字の入力・変更（中中）と 300 302 の線、110 09、101 01 の 0 1、中下の 01 01 の文字、半円と 0 度をまたぐ円弧、色の値のない a2 の全円、点 30000、指示回数 0 の a3 の弓形も描く（見本の値より広く受け付ける所：中下の文字・a2 の全円・2 本の指示線の交わる角度は線の角度を限らず、a3 は 0〜360 度の中のどの角度も、2 本の指示線の 01 01 の行は線色・線種を書いたものも、110 09 の行の座標は見ずに、0 度をまたぐ円弧は始めが -360〜0 度（両端は含まない）、終わりが 0 度より大きく、開きが 360 度未満のどの角度も（見本は -60〜60 度）、半円は半径・中心・個数を限らずに受け付ける。段階 8 の 3 つめ（104-s8d）で、指示回数 0 の記号の最初の倍率の行 700（00 00 の線だけ）、マウスで決める倍率の記号の右中の 3 行と 760 の Y の倍率が 1 でない文字、2 本の指示線の記号の 220 02 のないもの、指示回数 2 の記号の 110 01 と 101 10 や 110 01 だけの切り方（100 00 は 110 01 だけのとき）も描く（見本の値より広く受け付ける所：700 の倍率は正のどの値も（見本は 0.5 と 2）、760 の Y の倍率が 1 でない文字は見本の形（左中の 1 行、基準点の Y）だけで倍率は正のどの値も（見本は 2）、右中・左中の 3 行以上は行の数を限らず、指示回数 2 の切り方の記号は、指示回数 1 の記号と同じ線・円の行を受け付け、終点の側から指示した置き方（from_end=True。水平な線だけ）も描く。100 00 の行がある記号の from_end=True は拒否する）。どれも、見本で確かめた回し方・置き方・値の扱いの組み合わせとして描く）。段階 8 の残り（104-s8e）で、0 度と 30 度の線の上の円弧（切る行 3 通り、値を書いたもの、-90〜90・90〜270 度、01 00 の円弧、ソリッド a1 と一緒のもの）、^1 で終わる中中の文字、指示回数 0 の中下・中上の文字の入力、マウスで決める倍率がマイナスのときの左中だけか右中だけの 25006 06、30 度の線での文字の入力・変更と 300 302 と点、線の制御コード 111 10・111 11・101 21、指示回数 2 の 01 01 の文字（中中）、指示回数 1.1、次の記号の番号「整数.1」も描く（範囲と、見本のない組み合わせは[線記号変形のデータを読む・記号を描く](line_symbol_data.md)の「段階 8 の残りで描けるようにした形」）。この文の前と後ろの制限や「拒否」のうち、ここに書いた形は描く。指示回数 0 は point の 1 点に角度 0 で置き、00 00 の行と文字の入力 20000 00、01 01 の線とソリッドだけ（最初の行の 15000 は番号を返す）。マウスで決める倍率の記号（760・762、指示回数 0）は、scale_point（Jw_cad でマウスで指示する倍率の位置 Q。point と同じ紙の上の mm）で倍率を決め、線 05 05・00 05・06 06・00 00、文字 05 05、文字の入力 25006 06 を描く（762 は Y の倍率を X にも使う。760 で基準点の Y が 0 なら Y の倍率は 1。長さ 0 になった線は描かない。文字は水平な行だけで、762 は倍率 0 以上、760 は X の倍率が正で Y の倍率 1 のとき（見本は X の倍率 2。1 とのごく小さい違いは 1 とする）と、Y の倍率が 1 でない正の値で、左中の 25006 06 の行 1 つが基準点の Y にあるとき（段階 8 の 3）だけ。2 行以上は左中・右中の 25006 06 どうしだけで、3 行以上は全部が左中か全部が右中のとき（ほかの組み合わせは冒頭の例外）。左中・右中は半角の文字の見本で確かめた。行の順に texts を使う。25006 06 の基準点は、なし・左中・右中だけ。scale は (1, 1) だけ）。scale は Jw_cad の［倍率］の欄の「横,縦」と同じ (横, 縦)。1 つの数は横と縦が同じ。横と縦が違う倍率は、記号の軸に沿って伸ばしてから回す（円は半径が横の倍率・偏平率が縦÷横の楕円。見本の偏平率は 0.5 と 2。円弧は角度を付けても描く。指示線 1 の記号の切れ目は横の倍率で伸びる）。マイナスは (-1, 1)・(1, -1) だけで、指示線がない記号を角度 0 で置くときと、上の指示線の上の円弧の記号の (-1, 1) だけ（裏返す。円弧は (-1, 1) では 0〜180 度、(1, -1) では 0〜90 度の中のものだけ）。横と縦が違う倍率・マイナスでの文字・楕円の行・指示線 1 の記号の 100 00 の行・指示回数 0 の記号は拒否。文字の入力・変更（20000 00・21000 00）は texts の文字を行の順に描き、数が合わなければ拒否。原点のずらし（500）は、指示線がない記号では読み飛ばす。コマンドの行 15000 は、指示線のない指示回数 1 の記号の最初か最後の行と、指示回数 0 の記号の最初の行で、ほかに描く行があるものだけ。実行せず、番号を返す（ほかの行は描く）。線色・線種を書いた行は 1〜9（線色 0 は書込み）。文字は基準点なしか「中中」（マウスで決める倍率の記号の 25006 06 は、なし・左中・右中）、倍率 1 だけ。08 の行は描かない。次の記号へ移る指定は描かずに番号を返す。上の形でない 2 本の指示線の記号、765〜768 などほかのマウスの倍率、マウスの倍率の記号の見本にない行、ほかの文字の入力・変更、倍率 1 で回した円弧・横と縦が同じで 1 でない倍率の円弧・00 00 でない円弧、上の形でない点・ソリッド（色の値のあるもの、上の形でない a1・a2・a3、ほかのソリッド、A' の Y が 0、線ソリッド）、レイヤを書いた線、線種 0 や 10 以上の値、中中以外の基準点（マウスで決める倍率の記号の 25006 06 の左中・右中をのぞく）、指示線 1 の記号の 00 00 の線・中中でない 00 00 の文字・110 01 以外の 1xx の行に線色・線種を書いたもの・線色 0 を書いた 1xx の線・楕円・上の形以外の円弧・01 01 でない文字・01 01 と 101 01 でない円、右を切る行だけの記号、見本と違う向きの指示線、線幅のある指示線への属性の写し、円弧のない記号の from_end と裏返しなどは、図面を変えずに拒否する。詳しくは[線記号変形のデータを読む・記号を描く](line_symbol_data.md)。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/line_symbol.py#L624)。

### `compare_drawings`

```python
compare_drawings(left, right, *, left_scope=None, right_scope=None, units='real', position_tolerance=0.0, angle_tolerance_degrees=0.0, text_size_tolerance=0.0, right_transform=None, line_coverage=True, max_candidate_pairs=2000000)
```

独立した2つのJWWを幾何・全属性・文字内容・群/層設定で比較し、5分類と保留を返す。

対応範囲・拒否条件：LINE/CIRCLE/ARC/POINT/TEXTと、mode0寸法（v420より前のSXFの部分のない寸法も、線と文字として扱う）・ブロック・ソリッド・確認済み円ソリッド。v230の図面は、ezjwwが線色の表を返さないため、線色の定義が確かめられずcomplete=False。寸法は内包を含め1件。ブロックは配置/定義全内容を比較し番号/日時の保存差を区別。到達可能な入れ子は局所構造で比較、画像/欠落/循環/未確認優先表現/未知塗り/曖昧/部分被覆はcomplete=False。units=real・許容0が既定、明示した右側剛体変換だけ。候補/複合展開上限、不正指定、入力変化は拒否。図面編集・確認JWWなし。詳細drawing_comparison.md。Archicadの書き出しをJw_cadで保存し直した寸法図形は、#69の形（editingのarchicad_dimension_shape）と一致するときだけ、外側の線種0を通し、補助線・補助点の位置も比べる。ランダム線・倍長線（11～19）は、v700の図面の直下の線・円・弧だけ比べ、線種の番号だけを比べる（頭の定めは比べない）。範囲の外は「比べられない」（#80）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/drawing_comparison.py#L306)。

```python
result = compare_drawings('before.jww', 'after.jww')
```

### `tategu_input_fingerprint`

```python
tategu_input_fingerprint(source, *, binding='file')
```

入力JWWまたはメモリ上モデルのSHA256を読み取り専用で取得する。

対応範囲・拒否条件：fileは原本の未編集モデルと実ファイルの一致必須。memory_modelは現在の全公開要素と16群縮尺をハッシュする。未知binding・保存不能モデル・入力変更は拒否。承認自体は証明しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/tategu_recognition.py#L20)。

### `recognize_planar_tategu`

```python
recognize_planar_tategu(source, *, tolerances, include_unmarked=True, max_candidate_pairs=2000000)
```

型別flag_bits検索と平面形状から建具候補・内法幅・開口中点・構成番号・根拠・曖昧さを返す。

対応範囲・拒否条件：平面LINE/真円ARC/CIRCLEの初版。入力SHAに結び付いた明示許容値必須。印なしも既定で検索し曲線属性番号は判定に使わない。複数解釈は保持し内法不明はNone。楕円/複合要素/未割当の建具印/関連付け不明はcomplete=False。組合せ上限は拒否または保留。内外・勝手は未確定、文字符号対応/断面立面/DAT照合/図面編集なし。completeは検査した候補の完全性であり全建具の検出保証ではない。許容値の自動流用禁止。docs/tategu_recognition.md参照。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/tategu_recognition.py#L106)。

### `create_read_view`

```python
create_read_view(source, *, include_metadata=None, schema_profile=None, max_snapshot_bytes=536870912, max_entities=1000000)
```

現在モデルを独立した不変の読取りビューへ固定する。

対応範囲・拒否条件：CadDocument/パスのみ。初期Reader条件を維持し、原本の開始/終了ハッシュ一致、不正番号/重複・未管理定義/非有限値、直列化512MiB/100万要素の上限を検査。数値上限はRAM上限でない。geometry/編集/保存/正規化なし。同時モデル更新は呼出し側で同期。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L235)。

### `resolve_file_reference`

```python
resolve_file_reference(path, reference, *, schema_profile='strict')
```

SHA付きの保存根番号＋子経路を、同一バイトのファイルから再取得する。

対応範囲・拒否条件：SHA違いは解析前拒否、schema_profileは明示一致。保存根番号は設定TEXTの除外前。型付き子経路/範囲/循環/深さを検査。編集/版変更をまたぐID、図面間対応/承認署名ではない。別プロセスのページ継続は未実装。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L311)。

### `ReadView.entity_count`

```python
ReadView.entity_count
```

この不変ビューの公開直下要素数を返す。

対応範囲・拒否条件：プロパティ。設定TEXTはビュー作成条件に従い、子は数えない。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L178)。

### `ReadView.entity`

```python
ReadView.entity(element_index, *, child_path=None)
```

現在のビューの公開番号・任意の型付き子経路から値を返す。

対応範囲・拒否条件：返却はJSONの独立コピー。値の3層とkind/bbox/text/properties/values/placement。読取りビューはbbox/幾何未計算。子の配置を適用しない。源の同経路の値は同一性の対応表でない。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L181)。

### `ReadView.entity_reader`

```python
ReadView.entity_reader()
```

`entity()` と同じ結果を返す読み手（`entity(element_index, *, child_path=None)` を持つ）を返す。多くの要素・子要素の属性を続けて読むときに使う。

対応範囲・拒否条件：ヘッダーとブロックの定義を、読み手の中で 1 回だけほどいて使い回す（`ReadView` には持たせず、読み手を捨てると放す）。結果・拒否は `entity()` と同じで、定義から取った値は写して返すので、結果を書き換えても次の結果に漏れない（#163）。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L185)。

### `ReadView.resolve`

```python
ReadView.resolve(reference)
```

同じビュー識別子の参照だけを解決する。

対応範囲・拒否条件：別ビュー/file参照、未知キー、番号/経路の型/範囲を拒否。永続IDでない。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L192)。

### `ReadView.summary`

```python
ReadView.summary()
```

直下の全件数・kind/保存群層別件数・定義/設定数を要約する。

対応範囲・拒否条件：表示中の先頭件数ではなく全ルート集計。子を根の件数へ二重計上しない。幾何の要約/評価ではない。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L200)。

### `ReadView.entities`

```python
ReadView.entities(*, limit=100, mode='details')
```

直下の一覧を件数制限付き、または件数/要約だけで返す。

対応範囲・拒否条件：limitは整数0～1000。mode details/count/summary。total/returned/truncated/details_omittedを区別する。バイト上限やカーソル/offset/別プロセス継続は未実装。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L207)。

### `ReadView.file_reference`

```python
ReadView.file_reference(element_index, *, child_path=None)
```

未編集モデルを再読込み照合して、SHA付きファイル参照を発行する。

対応範囲・拒否条件：他部分/ヘッダー/定義/版等を変更したビュー、新規未保存要素、変化した原本を拒否。source_indexを固定保存根番号へ変換。通常Readerで再読込みするので大図面では費用がかかる。 詳細docs/read_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/read_view.py#L219)。

### `entity_geometry`

```python
entity_geometry(view, element_index, *, child_path=None, units='real', basis='current', text_mode='glyph', fields=None, curve_tolerance=None, limits=None)
```

不変ビューの1要素・子経路を共通形状で返す。

対応範囲・拒否条件：real/paper、current/persisted、欄別status。論理外形・輪郭・中心・代表点・通常文字枠。字形は未判定、特殊flag/楕円/未知構造を推測しない。通常文字枠の終点数値ガードはmax(64*ulp(M),1e-9*L)、実寸換算1e-4mm以上なら未判定。図面許容でなく元終点は変更しない。曲線の折線化は明示誤差必須。編集・保存なし。 詳細docs/geometry_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/geometry_view.py#L94)。

### `iter_geometry`

```python
iter_geometry(view, indexes=None, *, units='real', basis='current', text_mode='glyph', fields=None, curve_tolerance=None, limits=None)
```

多くの要素の共通形状を、1 つずつ返す（全部をためない）。`indexes` を省くと全部のルートを昇順に返す。

対応範囲・拒否条件：要素 1 つに結果 1 つで、各結果は `entity_geometry()` と同じ（求められない要素も `undetermined` の結果として返す）。ヘッダーと定義を 1 回だけほどいて使い回す。引数と `indexes`（list・tuple・range の要素番号）は呼んだ時に確かめる。ルートだけで、子経路は `entity_geometry()` を使う。時間上限はない。 詳細docs/geometry_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/geometry_view.py#L100)。

### `geometry_page`

```python
geometry_page(view, *, units='real', basis='current', text_mode='glyph', fields=None, curve_tolerance=None, limits=None, limit=100, mode='details', max_seconds=30.0)
```

共通形状の件数制限付き詳細、件数のみ、全件の判定要約を返す。

対応範囲・拒否条件：detailsは最大1000ルート。時間上限/展開上限を明記し、評価完了と全欄確定を分離。countは幾何計算なし。別プロセス継続なし。 詳細docs/geometry_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/geometry_view.py#L115)。

### `text_frame_distance`

```python
text_frame_distance(geometry, point_value, *, boundary=False)
```

確定した文字枠の領域または境界への距離を返す。

対応範囲・拒否条件：字形への距離ではない。枠未判定なら距離も未判定。geometryのunitsを用い、非有限点/不正な入力を拒否。全要素の最近検索ではない。 詳細docs/geometry_view.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/geometry_view.py#L144)。

### `at_point`

```python
at_point(view, point, *, tolerance, units='real', query=None, text_mode='glyph', target='shape', basis='current', limit=100, mode='details', max_seconds=30.0, limits=None)
```

指定点から明示距離以内にある全ルートを、不変ビューから検索する。

対応範囲・拒否条件：tolerance必須、real/paper、既存JSON query。文字枠はtext_mode=frameを明示。未判定を除外せず理由と上下限を返す。親1候補/部品経路、件数制限/要約。図面編集/GUI/続き取得なし。 詳細docs/spatial_search.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/spatial_search.py#L137)。

### `nearest`

```python
nearest(view, point, *, tie_tolerance, max_distance=None, units='real', query=None, text_mode='glyph', target='shape', basis='current', limit=100, mode='details', max_seconds=30.0, limits=None)
```

全対象の最小距離から明示tie_tolerance以内の同距離候補を全て返す。

対応範囲・拒否条件：tie_tolerance必須、max_distance任意。未知候補があれば既知最小を全体最近と呼ばず、confirmed/provisional/unresolvedを分ける。target=anchorsは保存基点距離だけ。上限/時間切れ/未知はcomplete=False。 詳細docs/spatial_search.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/spatial_search.py#L142)。

### `load_workflow_settings`

```python
load_workflow_settings(work_dir)
```

明示した作業フォルダ直下のTOMLを読取り、原文/生SHA/解析値を返す。

対応範囲・拒否条件：UTF-8/BOMなし/64KiBまで。既定careful、不在のみ既定扱い。不正/未知/安全設定/リンクを拒否。openから暗黙に呼ばない。 詳細docs/workflow_settings.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/workflow_settings.py#L54)。

### `resolve_workflow_settings`

```python
resolve_workflow_settings(loaded, *, instruction_overrides=None, instruction_evidence=None)
```

チャット>設定>carefulで差し替えの実効値・出所・設定スナップショットを解決する。

対応範囲・拒否条件：archive/delete、archive_groupは整数0～15/first_empty。profileはcareful/quickのみ。file退避先の非適用を明示、deleteと今回の退避指定矛盾/不正な内容/改ざんを拒否。承認や図面編集なし。 詳細docs/workflow_settings.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/workflow_settings.py#L86)。

### `resolve_opening_settings`

```python
resolve_opening_settings(loaded, *, instruction_overrides=None, instruction_evidence=None)
```

明示ロード済み設定からチャット>ファイル>rejectで開く方針と出所/SHAを解決する。

対応範囲・拒否条件：設定v1/v2、v2 opening.rebro_schema0=reject/normalize。careful/quickとは独立。openや正規化を実行せず、未知項目/不正値/改ざんを拒否。 詳細docs/workflow_settings.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/workflow_settings.py#L124)。

### `replacement_reference_points`

```python
replacement_reference_points(source)
```

群3/層0の仮点の公開番号・実寸座標・内容を読む。

対応範囲・拒否条件：現行strict Readerを使用。点は読取りだけで、取込み/削除対象にしない。番号はその元図面の現在のもの。 詳細docs/workflow_settings.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/replacement_workflow.py#L10)。

### `inspect_schema_normalization`

```python
inspect_schema_normalization(source)
```

原本を読取りだけで正規化対象/不要/対象外と診断する。

対応範囲・拒否条件：観測済みのクラスのschema0だけ（v600は3クラス、v700は点・ソリッドを加えた5クラスで、点・ソリッドは観測した形だけ）。対象外の宣言の理由はoutside_observed_schema0_scope。未知名/schema/offset・列挙完了/停止位置を返し、未知本文を走査で飛ばさない。 詳細docs/schema_normalization.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/normalization.py#L82)。

### `normalization_edit_dependencies`

```python
normalization_edit_dependencies(result_path, normalized_source)
```

正規化の成功結果/計画/manifest/原本を検証し別の編集計画の依存パスを返す。

対応範囲・拒否条件：検証済みpublished結果に含まれる出力だけ。欠落/改ざん/原本・出力変更を拒否。編集/承認/再正規化はしない。 詳細docs/schema_normalization.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/normalization.py#L263)。

## 縮尺・座標

### `CadDocument.get_group_scale`

```python
CadDocument.get_group_scale(layer_group: int)
```

指定層群の縮尺分母を読む。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。縮尺変更で紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L254)。

### `CadDocument.set_group_scale`

```python
CadDocument.set_group_scale(layer_group: int, scale: float, *, keep_real_size: bool = False, scale_point_markers: bool = False, scale_text_size: bool = False, allow_protected: bool = False)
```

縮尺分母を変更する。既定（keep_real_size=False）はJw_cadの「図寸固定」と同じで、既存要素の紙面座標は変えず、実寸が変わる。keep_real_size=TrueはJw_cadの［縮尺・読取 設定］の「実寸固定」と同じで、その群の要素の紙面の値に「元の分母 / 新しい分母」を掛けて実寸を保つ（#142）。線・円・だ円・円弧・だ円の弧・点・ソリッド・円のソリッド・ハッチの線は位置と半径（扁平率・傾き・角度は変えない。だ円の弧は151-s4の見本で確かめた）、ブロックを置いたものは位置とその倍率を換算し、ブロックの定義は変えない。文字は大きさ・文字種・字間を変えず、文字の中心を換算した所へ動かす。scale_text_size=Trueは画面の「文字サイズ変更」のチェックにあたり、文字の始点・終点・幅・高さ・字間に倍率を掛け、文字種を0にする（keep_real_size=Trueのときだけ使える。#151）。このときは、Jw_cadと最後の桁が違うことがある（151-s3の見本の1/30で、位置は最大6e-14mmほど、大きさは最大3e-14mmほど、角度は最大2e-13度ほど。1/100でも大きさの最後の桁が違うことがある）。新しい縮尺が今の縮尺と同じときは、scale_text_size=Trueでも文字種を変えない。図面を使ううえでの違いはない。scale_text_size=Trueでも、ブロックの定義の中の文字は変えない（151-s4の見本で、Jw_cadも変えなかった）。角度のある文字は回転した枠の中心を動かし、角度は換算した後の始点から終点への向きで計算し直す。角度のある文字だけは、Jw_cadと最後の桁が違うことがある（151-s1bの見本で位置は最大3e-14mmほど、角度は最大1e-13度ほど。16個のうち位置は11個、角度は12個がビット単位で同じ）。図面を使ううえでの違いはない。縦書きの文字（Jw_cadは要素の印flagの32の位で記録する）は、中心の高さに文字の幅を使って動かす（角度0のものと、印32のちょうど90°のもの。#151）。印の値は、合成の図面で、Jw_cadがその印の文字を縮尺の変更でどう動かすかだけを確かめた（どの操作で付く印かは確かめていない）。scale_point_markers=Trueは画面の「点マーカサイズ変更」のチェックにあたり、点の記号の倍率も換算する（keep_real_size=Trueのときだけ使える）。SXFの印のある寸法図形・中の補助の欄が0でない寸法図形・値の文字がふつうの文字なら拒否する形か縦書きか要素の印が16400のほかの寸法図形・値の文字の角度が寸法線の向きと合わないか-180度より大きく180度以下のほかの寸法図形・値の文字が寸法線のまん中からずれた寸法図形・寸法線の長さが0の寸法図形・scale_text_size=Trueのときに値の文字の字間が0でない寸法図形・要素の印（flag）が見本で確かめた値（0・2・32・34・2048・2050・2080・16384・16386・16400・16402・16432・17424・18448）のほかの文字・角度のある縦書きの文字（印32の90°のほか）・角度と始点から終点への向きが合わない文字（1e-6度より大きく違うもの）・角度が-360度より大きく360度より小さいほかの文字・角度0で始点と終点の高さが違う文字・始点と終点が同じ文字・画像（^@で始まる文字）・字形の名前が@で始まる文字や空の文字・半角の英数字記号と全角の文字（CP932で2バイト）と半角のかなのほか（改行など）を含む文字・文字種0～10のほかの文字・中に線・円弧・円（どちらもだ円でないもの。定義の中のだ円の弧は、まだ拒否する）・ソリッド・文字（画像・縦書き・@の字形でない、要素の印0のもの）・点（仮点でないもの）・入れ子のブロック（中身も同じ範囲）のほかを持つか中身のない（または定義のない）ブロック・まるい円の全体のほかの円のソリッド・ほかの種類の要素が群に1つでもあるときは、理由と数を示して何も変えずに拒否する。保護（「／」「×」）のある群の縮尺は、図寸固定ではふだん拒否し、allow_protected=Trueのときだけ縮尺の値を変える。実寸固定は、allow_protected=Trueでも拒否する（146-p1の見本で、Jw_cadは保護のある群の縮尺の欄を灰色にして変えさせなかった）。保護のある層を持つ群の実寸固定は、allow_protected=Trueがないときは群の全体を何も変えずに拒否し、allow_protected=Trueのときだけ、保護のある層の要素も同じ決まりで換算する（146-p1の見本で、Jw_cadは保護のある層と保護のない層の要素を同じに動かし、保護の印を変えなかった。見本は線と文字、文字サイズ変更・点マーカサイズ変更なし、1/50から1/100。#146）。このとき、scale_text_size=True・scale_point_markers=Trueは、見本がないので拒否する。縮尺が変わるときは、保護の欄が0・1・2のほかの図面を、allow_protected=Trueでも拒否する。今と同じ縮尺のときは保護を見ない。計画では、allow_protected=Trueの縮尺の変更の行に、計画を作った時の群と16の層の保護の印（protection_at_plan_start）を出す。換算した要素がjwwkitの要素の確かめを通らないときも、keep_real_sizeで始まる文で拒否する。寸法図形は、寸法線の端と寸法の外の補助の線・点を換算し、値の文字は寸法線のまん中から置き直す（寸法線との間あきは変えず、文字の向きに沿った位置はscale_text_size=Trueのときだけ倍率を掛ける。角度と文字列は変えない。151-s4・151-s5の見本で、横・縦・30°の斜め・値が下側・補助線の長さが違うものを確かめた。Jw_cadと最後の桁が違うことがある：位置は最大1e-13mmほど、角度は最大4e-13度ほど）。仮点は動かさない（scale_point_markers=Trueのときは、見本で確かめていないので仮点のある群を拒否する）。割り切れない倍率で換算して元の分母に戻しても、文字の位置などは最後の桁まで元に戻らないことがある。新しい縮尺が今の縮尺と同じときは、要素を変えない（拒否もしない）。全レイヤグループの縮尺変更の形はない。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。既定（図寸固定）の縮尺変更では、紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L259)。

### `CadDocument.convert_point`

```python
CadDocument.convert_point(point, *, layer_group=0, from_units='paper', to_units='real')
```

指定層群の縮尺で紙面mmと実寸mmの座標を換算する。DXF用紙原点は加算しない。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。縮尺変更で紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L269)。

### `CadDocument.line_points`

```python
CadDocument.line_points(index, *, units='paper')
```

LINE両端点を指定単位で返す。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。縮尺変更で紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L283)。

### `JwwDocument.get_group_scale`

```python
JwwDocument.get_group_scale(layer_group)
```

指定層群の縮尺分母を読む。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。縮尺変更で紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L80)。

### `JwwDocument.set_group_scale`

```python
JwwDocument.set_group_scale(layer_group, scale)
```

縮尺分母を変更する。既存要素の紙面座標は自動変更しない。

対応範囲・拒否条件：層群0～15の整数、縮尺は有限正数、座標は有限2成分。paper/real以外を拒否。line_pointsはLINEのみ。縮尺変更で紙面位置は変わらず実寸が変わる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L86)。

### `text_advance`

```python
text_advance(content, *, size_x=2.5, spacing=0.0)
```

限定した文字セル幅から保存用の文字送り長さを計算する。

対応範囲・拒否条件：紙面mm、有限正幅、width+spacing>0、空/制御文字/不対サロゲートを拒否。text_endpointは確認済みフォント・alignment1～9・文字角度は度。描画フォントの字幅測定ではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/text_metrics.py#L19)。

### `text_endpoint`

```python
text_endpoint(start, content, *, size_x=2.5, size_y=2.5, spacing=0.0, angle=0.0, font_name='ＭＳ ゴシック', alignment=1)
```

確認済みフォントの保存文字送りから終点を求める。描画境界ではない。

対応範囲・拒否条件：紙面mm、有限正幅、width+spacing>0、空/制御文字/不対サロゲートを拒否。text_endpointは確認済みフォント・alignment1～9・文字角度は度。描画フォントの字幅測定ではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/text_metrics.py#L47)。

## 追加

### `CadDocument.add_line`

```python
CadDocument.add_line(start, end, *, layer_group=0, units='paper', allow_protected=False, **attributes)
```

直線を追加し、追加モデルを返す。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L293)。

```python
cad.add_line((0, 0), (1000, 0), units='real', layer=2)
```

### `CadDocument.add_text`

```python
CadDocument.add_text(start, end=None, content=None, *, layer_group=0, units='paper', allow_protected=False, **attributes)
```

文字を追加する。end省略時は限定した規則で終点を計算する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 end省略時は確認済みフォント/alignment、幅欄・flag0等の自動計算条件に限定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L307)。

```python
cad.add_text((0, 0), content='ABC', size_x=3, size_y=3)
```

### `CadDocument.add_circle`

```python
CadDocument.add_circle(center, radius, *, layer_group=0, units='paper', flatness=1.0, tilt_angle=0.0, allow_protected=False, **attributes)
```

全周円または楕円を追加する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 扁平率は有限正数。全周専用なのでstart_angle/arc_angle/is_full_circleの上書きを拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L349)。

### `CadDocument.add_point`

```python
CadDocument.add_point(position, *, layer_group=0, units='paper', allow_protected=False, **attributes)
```

通常点またはコード点の保存モデルを追加する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 普通点は角度/倍率が保存されないため非ゼロ拒否。コードはuint32。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L369)。

### `CadDocument.add_solid`

```python
CadDocument.add_solid(points, *, rgb=None, layer_group=0, units='paper', allow_protected=False, **attributes)
```

4つの保存頂点スロットからソリッドを追加する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元頂点4個。外周順1,3,2,4。色1～10、RGBは色10の0～255整数3個のみ。不正組合せを拒否。 作図見本SXF102/104/110/112のstyle1/31・flag0、ネイティブ移動対照の102/104/110/112のstyle1・flag2に限定。新規SXF省略線種は作成見本の31、既存値は変更しない。CadDocumentはpoints/rgb/units引数、JwwDocumentはSolidモデル。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L381)。

### `CadDocument.add_circle_solid`

```python
CadDocument.add_circle_solid(center, radius, *, solid_mode=100.0, flatness=1.0, tilt_angle=0.0, start_angle=0.0, arc_angle=2 * math.pi, rgb=None, inner_radius=None, layer_group=0, units='paper', allow_protected=False, **attributes)
```

円/楕円の全円・弓形ソリッドを追加する。塗り種別と保存属性を保持する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。標準色ではpen_style101、solid_mode5(弓形)/100(全円)、flag0/2048。有限正半径/扁平率、正の掃引は2π以下、全円は2πと開始角0。位置/半径はpaper/real、角度rad。追加属性はLineモデルと同じcolor/width/layer/group/flagでlinetype指定不可。色1～10、10の場合だけrgb整数0～0xffffffを指定。未観測モード/円周、退化、未知フラグ、不正属性は追加前に拒否。 実測したSXF107全円/104正掃引弓形はflag0/2、114負掃引弓形もflag0/2。SXF楕円は未観測で拒否。inner_radiusを指定するとSXF107・flag0/2・真円全周の円環105（内半径が正かつ外半径未満）。座標/内外半径はunits、回転はrad。円環の非等方変形・楕円/部分円環/未観測色フラグを拒否。円環の内半径は、Jw_cadのDXF出力では失われる。JWW全属性一致と無編集native対照を条件に、この欠落だけ承認済み。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L393)。

```python
cad.add_circle_solid((0, 0), 3, solid_mode=100., color=7)
```

### `CadDocument.add_arc`

```python
CadDocument.add_arc(center, radius, start_angle, arc_angle, *, layer_group=0, units='paper', allow_protected=False, **attributes)
```

共有円レコードを使って円弧を追加する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L533)。

### `JwwDocument.add_line`

```python
JwwDocument.add_line(start, end, **attributes)
```

直線を追加し、追加モデルを返す。

対応範囲・拒否条件：有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L95)。

### `JwwDocument.add_rectangle_hatch`

```python
JwwDocument.add_rectangle_hatch(bounds, **parameters)
```

矩形で切り取った平行LINE群を追加する。境界と関連付けは作成しない。

対応範囲・拒否条件：有限正pitch/spacing、lines_per_groupは1/2/3、max_linesは正整数、組幅<pitch。角度は度、既定flag32。既知GUI一致条件以外は数学的生成であり、登録ハッチの意味は推定しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L103)。

```python
new.add_rectangle_hatch((0, 0, 100, 100), angle_degrees=45, pitch=10)
```

### `JwwDocument.add_circle`

```python
JwwDocument.add_circle(center, radius, **attributes)
```

全周円または楕円を追加する。

対応範囲・拒否条件：有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L114)。

### `JwwDocument.add_arc`

```python
JwwDocument.add_arc(center, radius, start_angle, arc_angle, **attributes)
```

共有円レコードを使って円弧を追加する。

対応範囲・拒否条件：有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L122)。

### `JwwDocument.add_point`

```python
JwwDocument.add_point(position, **attributes)
```

通常点またはコード点の保存モデルを追加する。

対応範囲・拒否条件：有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 普通点は角度/倍率が保存されないため非ゼロ拒否。コードはuint32。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L128)。

### `JwwDocument.add_text`

```python
JwwDocument.add_text(start, end=None, content=None, **attributes)
```

文字を追加する。end省略時は限定した規則で終点を計算する。

対応範囲・拒否条件：有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 end省略時は確認済みフォント/alignment、幅欄・flag0等の自動計算条件に限定。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L136)。

### `JwwDocument.add_dimension`

```python
JwwDocument.add_dimension(line, text, **attributes)
```

Line・Text・補助線・点から固定構造の寸法を追加する。

対応範囲・拒否条件：寸法自動計算/自動関連付けはしない。新規寸法はSXF0、Line/Text、補助線2本/補助点4個の確認済み構造。set_dimension_textは既存DIMENSIONと文字列のみ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L148)。

### `JwwDocument.add_solid`

```python
JwwDocument.add_solid(points, **attributes)
```

4つの保存頂点スロットからソリッドを追加する。

対応範囲・拒否条件：有限2次元頂点4個。外周順1,3,2,4。色1～10、RGBは色10の0～255整数3個のみ。不正組合せを拒否。 作図見本SXF102/104/110/112のstyle1/31・flag0、ネイティブ移動対照の102/104/110/112のstyle1・flag2に限定。新規SXF省略線種は作成見本の31、既存値は変更しない。CadDocumentはpoints/rgb/units引数、JwwDocumentはSolidモデル。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L156)。

### `rectangle_hatch_lines`

```python
rectangle_hatch_lines(bounds, *, angle_degrees=45, pitch=10, origin=(0, 0), lines_per_group=1, line_spacing=1, max_lines=10000, **attributes)
```

矩形で切り取った平行Lineモデル群を返す。図面にはまだ追加しない。

対応範囲・拒否条件：有限正pitch/spacing、lines_per_groupは1/2/3、max_linesは正整数、組幅<pitch。角度は度、既定flag32。既知GUI一致条件以外は数学的生成であり、登録ハッチの意味は推定しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/hatch_geometry.py#L12)。

### `Line`

```python
Line(start: tuple[float, float], end: tuple[float, float], color: int=2, linetype: int=1, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/line.py#L7)。

### `Circle`

```python
Circle(center: tuple[float, float], radius: float, start_angle: float=0.0, arc_angle: float=2 * math.pi, tilt_angle: float=0.0, flatness: float=1.0, is_full_circle: bool=True, color: int=2, linetype: int=1, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/circle.py#L7)。

### `Point`

```python
Point(position: tuple[float, float], is_temporary: bool=False, code: int=0, angle: float=0.0, scale: float=0.0, color: int=2, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。 普通点は角度/倍率が保存されないため非ゼロ拒否。コードはuint32。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/point.py#L7)。

### `Text`

```python
Text(start: tuple[float, float], end: tuple[float, float], content: str, text_type: int=0, size_x: float=2.5, size_y: float=2.5, spacing: float=0.0, angle: float=0.0, font_name: str='ＭＳ ゴシック', alignment: int=1, color: int=2, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。有限2次元位置と確認済み保存属性。CadDocumentの位置/半径はunits、JwwDocumentは紙面mm。TEXTの幅/高さ/間隔は紙面mm・角度は度、円弧/傾きはrad。層/群0～15、候補全保存欄の直列化/読戻し一致を追加前検査。未定義色/線種、不正整数欄、保存不能な符号化は追加前拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/text.py#L7)。

### `Solid`

```python
Solid(points: tuple, rgb: tuple | None=None, color: int=2, linetype: int | None=None, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。有限2次元頂点4個。外周順1,3,2,4。色1～10、RGBは色10の0～255整数3個のみ。不正組合せを拒否。 作図見本SXF102/104/110/112のstyle1/31・flag0、ネイティブ移動対照の102/104/110/112のstyle1・flag2に限定。新規SXF省略線種は作成見本の31、既存値は変更しない。CadDocumentはpoints/rgb/units引数、JwwDocumentはSolidモデル。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/solid.py#L7)。

### `Dimension`

```python
Dimension(line: Line, text: Text, aux_lines: list=field(default_factory=lambda: [Line((0, 0), (0, 0)) for _ in range(2)]), aux_points: list=field(default_factory=lambda: [Point((0, 0)) for _ in range(4)]), sxf_mode: int=0, color: int=2, linetype: int=1, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=8192)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。寸法自動計算/自動関連付けはしない。新規寸法はSXF0、Line/Text、補助線2本/補助点4個の確認済み構造。set_dimension_textは既存DIMENSIONと文字列のみ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/dimension.py#L10)。

## 編集

### `CadDocument.delete_entity`

```python
CadDocument.delete_entity(index, *, allow_protected=False)
```

指定公開番号の要素1個を削除する。定義は自動削除しない。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。公開番号を指定し、不正番号/bool/一括番号重複を拒否。削除は形状変換をしないため未知型も選択自体は可能。空の一括選択は何もしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L142)。

### `CadDocument.delete_entities`

```python
CadDocument.delete_entities(indices, *, allow_protected=False)
```

指定公開番号の要素群を一括削除する。定義は自動削除しない。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。公開番号を指定し、不正番号/bool/一括番号重複を拒否。削除は形状変換をしないため未知型も選択自体は可能。空の一括選択は何もしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L148)。

### `CadDocument.move_entities`

```python
CadDocument.move_entities(indices, delta, *, units='paper', allow_protected=False)
```

選択要素群を全件検証後に一体として平行移動する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類。円ソリッドの標準色は101・mode5/100・flag0/2048、SXFはadd_circle_solid記載の観測プロフィールと105真円円環に限定。移動は中心だけ変更し他欄を保持。不正番号/bool/一括重複、未知形状/未観測円ソリッドを拒否。SXFの形0の寸法図形で、補助線・補助点の全部に0でない座標があるもの（Archicadの書き出しをJw_cadで保存し直したものなど）は、Jw_cad 10.03.6と同じく補助も寸法線と同じだけ動かす。一部だけに座標があるものは拒否する（#73）。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。移動量は有限値、unitsはpaper/real。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L154)。

```python
cad.move_entities([0, 1], (100, 0), units='real')
```

### `CadDocument.move_entity`

```python
CadDocument.move_entity(index, delta, *, units='paper', allow_protected=False)
```

要素1個の関連保存座標を一体として平行移動する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類。円ソリッドの標準色は101・mode5/100・flag0/2048、SXFはadd_circle_solid記載の観測プロフィールと105真円円環に限定。移動は中心だけ変更し他欄を保持。不正番号/bool/一括重複、未知形状/未観測円ソリッドを拒否。SXFの形0の寸法図形で、補助線・補助点の全部に0でない座標があるもの（Archicadの書き出しをJw_cadで保存し直したものなど）は、Jw_cad 10.03.6と同じく補助も寸法線と同じだけ動かす。一部だけに座標があるものは拒否する（#73）。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。移動量は有限値、unitsはpaper/real。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L160)。

### `CadDocument.set_entity_attributes`

```python
CadDocument.set_entity_attributes(index, *, color=None, linetype=None, width=None, layer=None, layer_group=None, preserve='paper', allow_protected=False)
```

色・線種・幅・レイヤ・層群を変更し、紙面または実寸の保持を指定する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。補助線・補助点に座標がある寸法図形（SXFの形0）の、群の変更で実寸を保つ縮尺の換算（preserve='real'で縮尺の違う群へ）は拒否する（#73）。Archicadの書き出しをJw_cadで保存し直した寸法図形は、見本で確かめた形（文字種の欄10000など。usage_guide）だけ、群・層の変更で外側の群・層だけを変え、外側の線種0を残す。この形で色・線種・線幅を一緒に変えるものは拒否する（#69）。Archicadの書き出しの設定によっては、寸法は寸法図形にならない。色は標準保存欄0～9/定義済みSXF、RGBソリッドだけ10、線種は標準1～9/定義済みSXF。v700の図面の線・円・弧（図面の直下）は、ランダム線・倍長線の11～19も（#68。ブロックの中・寸法・ソリッド・v600、ひな形への写しは拒否。群の取り込みはsettings_policyの決まりに従う。ハッチは受け付け）。完全一致SXF名も可、未定義/予約/無名未確認欄は拒否。幅0～65535、層/群0～15。円ソリッドの標準色は101・mode5/100・flag0/2048、SXFはadd_circle_solid記載の観測プロフィールと105真円円環に限定。線種欄は原本の101/105から変更不可、RGB保存形式の切替えを拒否。異縮尺realは中心/外半径/円環内半径を換算し他欄を保持。TEXT/POINT/BLOCKの線種、TEXT/DIMENSIONの幅、文字種付き寸法の色変更と下記の形以外の群・層の変更、文字種付き文字/コード点の異縮尺実寸保持を拒否。v700/文字種1/等縮尺/群だけの指定/既知flag0または2/mode0で補助線と点がゼロのプレースホルダー/内包線と文字の所属が元群と一致、に限り外側群のみ変更して内包全属性とflagを保持する限定対応（承認済み計画の実行・全属性/DXF/PDF受入れ済み）。この限定対応では、異縮尺・色/線種/幅/レイヤとの同時変更は拒否し、この形の層の変更も拒否する。文字種1～10の寸法の群・層の変更は、Jw_cadの寸法図形で確かめた形（v700、SXFの形0、外側の印8192か8194（8194はJw_cadで一度移した寸法）、寸法線8192・文字16400・補助0の印、補助線と点の座標がゼロ、中の部品が全部同じ1つの群・層、外側・中の部品・行き先の群が等縮尺）に限り、Jw_cadと同じく外側の群・層だけを変え、中の部品の群・層・印は変えない（Issue #62、VERIFICATION.mdの17）。Jw_cadが移すときに足す印2は書かない（ある印は残す）。外側の印がほかの値の形、補助線・点に座標がある形、中の印が違う形などは拒否。文字種0の寸法は今までどおり中の部品の群・層も変える（Jw_cadは文字種0も外側だけを移すので、図面はJw_cadと違う。表示は同じ。根拠の見本は、文字の欄を書き換えた入力をJw_cadで開いて保存したもので、Jw_cadの画面だけでは作っていない）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L204)。

```python
cad.set_entity_attributes(0, layer_group=1, preserve='real')
```

### `CadDocument.set_text`

```python
CadDocument.set_text(index: int, content: str, *, recalculate_end: bool=False, allow_protected=False)
```

文字本文を変更する。CadDocumentでは指定時だけ終点も再計算する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。負/bool/範囲外番号、非TEXT/非文字列、保存不能な符号化/不対サロゲートを変更前拒否。終点自動計算は確認済みフォント、alignment1～9、幅欄/flag0のみ。空/制御文字、不正幅/間隔を拒否。候補全保存欄をメモリ往復で検証。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L227)。

```python
cad.set_text(0, '変更文字', recalculate_end=True)
```

### `CadDocument.recalculate_text_endpoint`

```python
CadDocument.recalculate_text_endpoint(index: int, *, allow_protected=False)
```

始点・本文・属性を保ち、限定した字幅規則でTEXT終点を更新する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。負/bool/範囲外番号、非TEXT/非文字列、保存不能な符号化/不対サロゲートを変更前拒否。終点自動計算は確認済みフォント、alignment1～9、幅欄/flag0のみ。空/制御文字、不正幅/間隔を拒否。候補全保存欄をメモリ往復で検証。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L245)。

### `CadDocument.set_group_state`

```python
CadDocument.set_group_state(layer_group, state, *, allow_protected=False)
```

非書込み群の表示状態だけを変更し、全要素・名称・縮尺を保持する。

対応範囲・拒否条件：hidden/display_only/editable（整数0/1/2も可）の状態欄DWORDだけ変更。bool/不正番号/未知状態、書込み選択3への変更・3からの変更、下の保護の決まりで変えられない群/層の変更を事前拒否。現在値3への同値指定は無変更。未解析ヘッダー・要素・定義・縮尺・名称・書込み先を保持。独立メモリで全保存/読戻し検証後だけ確定し、safe_editの計画にも対応（計画の動作のkwargsにallow_protectedを書ける）。保護（#138）：保護「／」（値1）の群・層そのものは変えられる（Jw_cadの画面と同じ）。保護「×」（値2）の群・層と、保護（1・2）のある群の中の層は、allow_protected=True（キーワードだけ、既定False。True・Falseのほかは TypeError）のときだけ変える。群の状態を変えるときは群の保護だけを見る（中の層の保護は見ない。今までと同じ）。保護の値は変えない。保護の欄が0・1・2のほかの群・層は、allow_protected=Trueでも拒否。見本で確かめた組み合わせ：「／」の群・保護のない群の「／」の層（ふつうに変える）、「×」の群・保護のない群の「×」の層と、「／」の群の中の保護のない層（印を外す→変える→付け直す）。確かめた部分の組み合わせとして扱うもの（見本はない）：「×」の群の中の層、「／」か「×」の群の中の「／」・「×」の層。どの見本でも、印を外して付け直すと変わるのは状態欄の1バイトだけだったため。所有者の話で確かめたもの（見本はない）：保護のない群で、中に保護のある層を持つものの状態の変更（Jw_cadの画面でも変えられる）。「／」の群で中に保護のある層を持つものを変えることは、確かめた部分の組み合わせとして扱う。見本はv700だけで、v600の図面は、手元の図面で違いが状態欄だけであることを確かめた範囲。計画では、allow_protected=Trueの動作の確かめの表（resource_targets）に、allow_protectedと、計画の時点の保護の値（protection_at_plan_start）を書く。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L451)。

### `CadDocument.set_layer_state`

```python
CadDocument.set_layer_state(layer_group, layer, state, *, allow_protected=False)
```

非書込みレイヤの表示状態だけを変更し、親群の状態を保持する。

対応範囲・拒否条件：hidden/display_only/editable（整数0/1/2も可）の状態欄DWORDだけ変更。bool/不正番号/未知状態、書込み選択3への変更・3からの変更、下の保護の決まりで変えられない群/層の変更を事前拒否。現在値3への同値指定は無変更。未解析ヘッダー・要素・定義・縮尺・名称・書込み先を保持。独立メモリで全保存/読戻し検証後だけ確定し、safe_editの計画にも対応（計画の動作のkwargsにallow_protectedを書ける）。保護（#138）：保護「／」（値1）の群・層そのものは変えられる（Jw_cadの画面と同じ）。保護「×」（値2）の群・層と、保護（1・2）のある群の中の層は、allow_protected=True（キーワードだけ、既定False。True・Falseのほかは TypeError）のときだけ変える。群の状態を変えるときは群の保護だけを見る（中の層の保護は見ない。今までと同じ）。保護の値は変えない。保護の欄が0・1・2のほかの群・層は、allow_protected=Trueでも拒否。見本で確かめた組み合わせ：「／」の群・保護のない群の「／」の層（ふつうに変える）、「×」の群・保護のない群の「×」の層と、「／」の群の中の保護のない層（印を外す→変える→付け直す）。確かめた部分の組み合わせとして扱うもの（見本はない）：「×」の群の中の層、「／」か「×」の群の中の「／」・「×」の層。どの見本でも、印を外して付け直すと変わるのは状態欄の1バイトだけだったため。所有者の話で確かめたもの（見本はない）：保護のない群で、中に保護のある層を持つものの状態の変更（Jw_cadの画面でも変えられる）。「／」の群で中に保護のある層を持つものを変えることは、確かめた部分の組み合わせとして扱う。見本はv700だけで、v600の図面は、手元の図面で違いが状態欄だけであることを確かめた範囲。計画では、allow_protected=Trueの動作の確かめの表（resource_targets）に、allow_protectedと、計画の時点の保護の値（protection_at_plan_start）を書く。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L459)。

### `CadDocument.set_display_states`

```python
CadDocument.set_display_states(write_target=None, groups=None, layers=None, *, allow_protected=False)
```

書込み先の移動と、群・層の表示状態の変更をまとめて行い、保存と同じ確かめ（全保存/読戻し）を最後に1回だけ行う（Issue #121）。変更が多い図面で、1回ごとに確かめる個別のAPIより速い。

対応範囲・拒否条件：write_targetは(群, 層)のtuple（set_write_targetと同じ）、groupsは{群: 状態}（set_group_stateと同じ）、layersは{(群, 層): 状態}（set_layer_stateと同じ）。当てる順番は、write_target、groups（渡した順）、layers（渡した順）で、書込み先の移動はいつも先に行う（個別のAPIで「移動の前に、移動にかかわる群・層の状態を変える」と拒否される形にはならない）。各変更の拒否の条件と文は個別のAPIと同じで、前の変更を当てた後の状態で判定する（例：移動の後に新しい書込みの群・層の状態を変える指定は、書込み選択として拒否）。保存の確かめのうち、図面全体の確かめ（未確認の構造の診断、メタデータ付きで開いた図面、ヘッダーの直接の編集、読取り専用の保存）は、個別のAPIと同じく変更のたびに行う。要素を書き出して読み直す確かめだけを最後に1回行うので、要素の書き出しで止まる図面（開けるが保存できない図面）では、後ろの指定の拒否の文が先に出ることがある（どちらでも図面は変わらない）。要素の書き出しは最後の状態だけで確かめ、途中の状態は確かめない（途中の状態は保存されない。保存する図面は、最後の状態で保存と同じ確かめを通る）。どれか1つでも拒否されるか、最後の確かめで拒否されたら、図面は何も変わらない（すべて当てるか、何もしないか）。allow_protected（キーワードだけ、既定False）は、groupsとlayersのすべての変更に効き（保護の決まりはset_group_state・set_layer_stateと同じ）、write_targetには効かない（保護のある群・層への書込み先の移動は、今までどおり拒否）。allow_protectedがTrue・Falseでないときは、ほかの指定より先にTypeErrorで拒否する（ほかの指定も不正なとき、個別のAPIとは先に出る文が違うことがある。どちらも図面は変わらない）。write_targetがtupleでない、groups・layersがdictでない、layersのキーが(群, 層)でないときはTypeError。何も変わらない指定だけなら、確かめを行わない。計画（safe_edit）の動作には足さない。計画では個別の3つの動作を並べ、続く表示状態・書込み先の動作は、同じ形で1回の確かめでまとめて当てる（共通の結果（edit_result、schema5）の計画の作成と実行は、動作ごとの記録を作るので、今までどおり1つずつ）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L468)。

### `CadDocument.set_write_target`

```python
CadDocument.set_write_target(layer_group, layer)
```

書込みの群と、その群の書込みの層を、指定した群・層へ移す（Issue #63）。移した後は、元の群・層の状態を set_group_state・set_layer_state で変えられる。

対応範囲・拒否条件：v700だけ。Jw_cad 10.03.6で書込みを切り替えたときと同じに、移す先の群・層を状態3（書込み）、元の書込みの群・層を2（編集可能）にする。移す先が表示のみ・非表示でも3になり、前の状態は残さない。ほかの群・層の状態と、書込みの群でない群の書込みの層は変えない。Jw_cadは保存のたびに設定の文字6件を書込みの群・層へ移す。jwwkitはset_write_targetのときだけ同じことをする（ほかの保存では変えない）。状態3の群が1つで図面の書込みの群と同じ、元の群と移す先の群の中で状態3の層が1つでその群の書込みの層と同じ、設定の文字が元の書込みの群・層にあり、その数が0件か6件の図面だけを受け付ける。決まりどおりでない図面、保護の欄が0でない群・層（保護のある層への移動は、146-h1 の見本でJw_cadも書込みの層を移さず群だけを移したので、allow_protectedもなく拒否のまま。#146）、同じ群・層の状態を先に変えた場合、v700以外（v600は「Jw_cadでVer.7.00形式に保存し直せば使える」と案内）を拒否する。同じ群・層への指定は無変更。要素・縮尺・名称は保持。独立メモリで全保存/読戻し検証後だけ確定し、safe_editの計画にも対応（計画の切替えを順に当てはめた結果と実行した切替えが違えば監査で止め、changes.jsonに切替え前後の書込みの群・層 `write_target_before`・`write_target_after` を書く。共通の結果の計画schema5は、画像の編集と同じく対象外）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L738)。

### `CadDocument.set_group_protection`

```python
CadDocument.set_group_protection(layer_group, protection)
```

群の保護の印を、0（なし）・1（「／」）・2（「×」）のどれかにする（Issue #146）。

対応範囲・拒否条件：保護の欄（4バイト）だけを変え、状態・書込み先・縮尺・名称・要素は保持する。印を付ける・外すのに allow_protected は要らない。protection は整数の0・1・2だけ（True・1.0・文字などはValueError）。今の保護の欄が0・1・2のほかなら拒否。書込みの群（状態3の群と、図面の書込みの群の欄が指す群）に印を付けるのは拒否する（見本がないため）。外すのはよい（変わるのは保護の欄だけで、結果は印のないふつうの形になる。見本はない）。受け付ける版は set_group_state と同じ（v600・v700。それより古い版は読むだけ）。同じ値の指定は無変更。Jw_cadでは、「／」の付いた所で「×」の操作（Ctrl＋Shift＋左クリック）をすると、付け替わらずに印が外れる（146-h1 の n5）。「／」から「×」への変更は、Jw_cadでは外してから付ける2回の操作に当たり、jwwkitは1回で同じ値にする（n3で外した後にn4で付けた結果と同じ）。所有者がJw_cad 10.3.6.0で作った見本（146-h1）と、Jw_cadが保存のたびに変えるヘッダーの所のほかはバイト単位で同じ。独立メモリで全保存/読戻し検証後だけ確定し、safe_editの計画にも対応（resource_targetsの行に、計画の時点の保護の印 `protection_at_plan_start` と、指定した値 `requested_protection` を出す。計画にない保護の変化と、計画で最後に指定した値と違う印は、監査で止める。changes.jsonに、変わった所の印の前と後 `protection_changes` を書く。共通の結果の計画schema5は対象外で、PLAN_OPERATION_UNSUPPORTEDで拒否する）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L509)。

### `CadDocument.set_layer_protection`

```python
CadDocument.set_layer_protection(layer_group, layer, protection)
```

層の保護の印を、0（なし）・1（「／」）・2（「×」）のどれかにする（Issue #146）。

対応範囲・拒否条件：set_group_protectionと同じ。書込みの層（状態3の層と、各群の書込みの層の欄が指す層。書込みの群でない群の中でも）に印を付けるのは拒否する（外すのはよい）。各群の中の書込みの層には付けられないので、先に、その群の別の層へ書込みを移す（例：層3-1へ書込みを移してから0-0へ戻すと、3-1は群3の書込みの層のまま残るので、3-1に印を付けるのは拒否する）。書込みの群の中の、書込みでない層には付けられる。保護のある群の中の層の印も付け外しできる（Jw_cadの見本はないが、手元の図面にある形）。印を付けた層は、set_layer_state・set_write_target・要素の編集で、Jw_cadの見本で付けた印と同じに扱う。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L516)。

### `CadDocument.set_layer_name`

```python
CadDocument.set_layer_name(layer_group, layer, name)
```

指定レイヤの名前だけを変更する。

対応範囲・拒否条件：層/群0～15、名称は文字列。CadDocumentは原CString符号化を保持し、表現できない名称は拒否。空/不完全CP932保存名は読取り時に補完しない。未知のヘッダー状態は編集しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L486)。

### `CadDocument.set_group_name`

```python
CadDocument.set_group_name(layer_group, name)
```

指定層群の名前だけを変更する。

対応範囲・拒否条件：層/群0～15、名称は文字列。CadDocumentは原CString符号化を保持し、表現できない名称は拒否。空/不完全CP932保存名は読取り時に補完しない。未知のヘッダー状態は編集しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L497)。

### `CadDocument.set_dimension_text`

```python
CadDocument.set_dimension_text(index: int, content: str, *, allow_protected=False)
```

寸法内包文字の表示本文だけ変更する。測定値や位置の自動計算はしない。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。寸法自動計算/自動関連付けはしない。新規寸法はSXF0、Line/Text、補助線2本/補助点4個の確認済み構造。set_dimension_textは既存DIMENSIONと文字列のみ。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L551)。

### `JwwDocument.set_layer_name`

```python
JwwDocument.set_layer_name(layer_group, layer, name)
```

指定レイヤの名前だけを変更する。

対応範囲・拒否条件：層/群0～15・文字列・CString表現可能な名称。空名の表示情報は既定表示名に戻る。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L60)。

### `JwwDocument.set_group_name`

```python
JwwDocument.set_group_name(layer_group, name)
```

指定層群の名前だけを変更する。

対応範囲・拒否条件：層/群0～15・文字列・CString表現可能な名称。空名の表示情報は既定表示名に戻る。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L70)。

### `LegacyDocument.set_text`

```python
LegacyDocument.set_text(index, content)
```

文字本文を変更する。CadDocumentでは指定時だけ終点も再計算する。

対応範囲・拒否条件：TEXTと文字列のみ。CP932で表せない文字を拒否。終点は再計算しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/legacy_document.py#L48)。

### `safe_edit.write_plan`

```python
safe_edit.write_plan(cad, indices, actions, output, plan_path, *, dependencies=(), selection=None, selection_limits=None, workflow=None, common_result=False)
```

対象/操作/各SHAを新規JSONへ出して終了する。通常schema2、selection付きschema3、workflow付きschema4、common_result=Trueで31メソッドのschema5。

対応範囲・拒否条件：未編集CadDocument・許可操作だけ。selectionは直下complete必須。workflowは既知の差し替えレシピ・設定スナップショット/実効値とactions/全監査の一致が必要。設定変化中の計画/未知/既存出力/競合/無許可対象を拒否。旧schema1～4維持。schema5は共通窓口だけ、workflow同時計画を拒否。承認や実行は行わない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L222)。

```python
receipt = write_plan(cad, [0], [{'op': 'move_entities', 'indices': [0], 'kwargs': {'delta': [100, 0], 'units': 'real'}}], 'new.jww', 'plan.json')
```

### `safe_edit.verify_plan`

```python
safe_edit.verify_plan(plan_path, *, approved_sha256)
```

承認した計画SHA256を照合し、元図面/要素/層群/レイヤ/定義/依存を再読込み検査する。

対応範囲・拒否条件：チャットで承認した64桁SHAを必須指定。変更・不正スキーマ/対象/操作・既存出力・入力/依存との競合を拒否。schema1は従来操作のみ。人の承認を署名で証明するAPIではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L304)。

```python
cad, plan = verify_plan('plan.json', approved_sha256=approved_plan_hash)
```

### `safe_edit.execute_plan`

```python
safe_edit.execute_plan(plan_path, *, approved_sha256)
```

検証後、宣言した編集だけ実行し別名保存/読直し/図形・定義・名称/縮尺差分を報告する。

対応範囲・拒否条件：編集24操作。元番号追跡・要素/定義の型別名。未知API/GUI実行/無許可対象/別名混用/依存変化/既存定義改変/保存不一致等を拒否。途中拒否は元図面不変・未保存。対応一覧はplan_api_coverage.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L471)。

```python
report = execute_plan('plan.json', approved_sha256=approved_plan_hash)
```

### `layer_tidy.analyze`

```python
layer_tidy.analyze(sample, target, *, position_tolerance=0.0, unmatched='keep', layer_settings='keep', group_settings='keep', strict=False)
```

見本の図面（建築だけを整理した図面）に合わせて、対象の図面の要素の行き先の群・層を決める（#56）。ファイルは書かない。戻り値は、review（数と理由。図面の中の文字・層と群の名前・図面の場所は入れない。名前は「違うかどうか」だけ）・moves（対象の要素の番号→行き先の群・層）・settings_actions。

対応範囲・拒否条件：照合は実寸mmの形と位置だけで、表示の状態（非表示・表示のみ）に関係なく、対象の全部の要素で行う。形の表し方と形の判定は、compare_drawingsと同じもの（同じ単位・許容・対応する種類）を使い、対象の要素ごとに、同じ形・位置の見本の要素を全部集める。文字の中身（ブロック・寸法の中も。中の要素が1対1に組にならないものは「あいまい」）と点の種類（仮点かどうか、記号）が同じものだけを一致とし、その行き先が1つなら移す（対象の写しが重なっていれば、全部を同じ行き先へ）。分割の具合だけが違う線はcompare_drawingsの線の組を使い、対象の線が見本の1本の線に完全に覆われるものも一致とする。行き先が1つに決まらないとき（見本の同じ形の要素が別の層にある。覆われる線の切れ端は除く）に限って、群・層のほかの属性（線色・線種・線幅・属性の印）がまったく同じものどうしで組み直し、1対1に決まるものだけ移す。すでに同じ属性の見本の要素と同じ層にある対象の要素は、そのまま（決め手に使わない）（reviewのmove_by_matchのattribute_tiebreak。形と位置で決まる要素には使わない）。それでも決まらない組、部分的に重なる線、見本の要素と同じ場所で文字の中身や点の種類（仮点かどうか）が違う要素、compare_drawingsの対応外の要素、縮尺の違う群への移動（換算しない）、編集APIが拒否する要素は、移さずにreviewのleft_aloneに理由つきで出す（strict=Trueなら、編集APIが要素か層・群の設定の変更を1つでも拒否するときに止める）。見本の線と同じ直線の上で一部だけ重なる対象の線は、部分的として一覧に出す。調べる組の数が200万を超えると止める。position_toleranceは既定0で、自動では選ばない（点が線の上にあるかの判定には、ほかに1e-9 mmの計算の誤差だけを許す）。unmatched：見本に無い要素を'keep'（そのまま）か('move', 群, 層)へ。移し先は、見本で使われていない層で、整理した後に残る要素がすべて見本に無い要素でなければならない（整理する前に空である必要はない。見本に一致して出ていく要素はかまわない）。移さずに残る要素（あいまい・部分的・中身の違い・対応外・縮尺・編集APIの拒否）が1つでもあれば、理由ごとの数を入れた文で拒否し（TidyRefused）、reviewのunmatched_layerにも数を出す。比べられないブロックなどの対応外の要素は、見本に無いと言い切れないので、移さない。layer_settings・group_settings：'keep'は移した先の層・群の状態と名前の見本との違いを一覧に出すだけ、'sample'は見本と同じにする（対象は、見本に一致した要素を移した先の層・群だけで、見本に無い要素の移し先には当てない。群の縮尺は変えない。書込みの状態・保護のために編集APIが拒否するものは、変えずに一覧に出す。保護「／」の群・層は、編集APIと同じく変える（#138）。allow_protectedは渡さないので、保護「×」の群・層と保護のある群の中の層は一覧に出す）。色・線種などの違いは移さず、数だけ出す。compare_drawingsの範囲に合わせて、Archicadの形の寸法図形と、11～19の線・円・弧も突き合わせる（#80）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/layer_tidy.py#L215)。

### `layer_tidy.write_plan`

```python
layer_tidy.write_plan(sample, target, output, plan_path, *, review_path=None, **options)
```

analyzeの結果から、safe_editの計画（行き先の層ごとにset_entity_attributesを1つ、続けて層・群の状態と名前の操作。群が変わらない要素には層だけを渡すので、同じ層へ行く要素に群が変わるものと変わらないものがあれば、その層の操作は2つになる。ただし、中の部品が別の群に保存された寸法は、今までどおり群も渡す（文字種0の寸法は、群を渡すと中の部品の群もそろうため。文字種付きの寸法は、群を渡しても外側だけが変わる））と、reviewのJSON（既定は計画の名前の拡張子を.review.jsonにしたもの）を書く。実行は、今までどおりチャットで承認したSHA256を付けてsafe_edit.execute_planで行い、原本は変えずに別名で保存する。

対応範囲・拒否条件：optionsはanalyzeと同じ。変えるものが何もなければ、reviewだけを書いて、理由ごとの数を入れた文で拒否する（計画は書かない）。計画・出力・reviewが既にあれば、計画を書く前に拒否する（上書きしない）。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/layer_tidy.py#L500)。

### `plan_building_replacement`

```python
plan_building_replacement(source, incoming, output, plan_path, *, work_dir, source_reference_indices, target_reference_indices, distance_tolerance, angle_tolerance, angle_units='deg', building_group=0, settings_policy='strict', archive_group=None, instruction_overrides=None, instruction_evidence=None)
```

明示work_dirの設定と今回の指示で、退避または削除を行うschema4承認計画だけを作成する。

対応範囲・拒否条件：v700/両建築群1:100/倍率1/非空・対象にブロック参照なし。基準2点/距離・角度許容必須。空でない/書込み/保護/退避先欠落/未知/不整合を変更前拒否。first_emptyは最小適格番号を固定。全非対象群と全体設定の不変を監査。実行は別のexecute_planとチャット承認。 詳細docs/workflow_settings.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/replacement_workflow.py#L14)。

### `edit_result.preview_plan_result`

```python
edit_result.preview_plan_result(plan_path, *, plan_sha256, limit=100, mode='details')
```

SHAが一致する計画を保存せず試行しprojected_countsを返す。

対応範囲・拒否条件：試行は承認ではない。現入力と対象/規則の一致必須、未知操作拒否。 limit=100/最大1000・mode=details/summary/count。詳細はdocs/edit_results.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/edit_result.py#L86)。

### `edit_result.write_edit_plan`

```python
edit_result.write_edit_plan(cad, indices, actions, output, plan_path, *, dependencies=(), selection=None, selection_limits=None, limit=100, mode='details')
```

31メソッドの承認計画と共通の見込み結果を作成する。

対応範囲・拒否条件：元モデル/図面を編集しない。schema5・対象/依存SHA/許可表を検証。JwwDocument/LegacyDocument/JWS/GUIは対象外。 limit=100/最大1000・mode=details/summary/count。詳細はdocs/edit_results.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/edit_result.py#L103)。

### `edit_result.execute_plan_result`

```python
edit_result.execute_plan_result(plan_path, *, approved_sha256, limit=100, mode='details')
```

承認SHAを検証しステージ編集・別名保存/読戻し・共通結果を記録する。

対応範囲・拒否条件：旧APIの戻り値/例外は維持。新窓口の既知拒否は結果へ、予期しない失敗はEditExecutionError.resultを付け再送出。新規.edit-result.jsonも上書き/入力競合を拒否。 limit=100/最大1000・mode=details/summary/count。詳細はdocs/edit_results.md。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/edit_result.py#L118)。

## 複写・変形

### `CadDocument.transform_entities`

```python
CadDocument.transform_entities(indices, *, allow_protected=False, **options)
```

基準点まわりに縦横倍率→回転→移動を行い、属性と非対象を保持する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類の表現可能な変換のみ。円ソリッドは101・モード5/100・フラグ0/2048に限定し、特異変換と未検証の塗りを拒否。空/重複/不正選択、非有限値、ゼロ倍率、文字グリフ反転、制御文字、未観測文字種/flag、文字種付き文字/寸法の拡縮・反転、コード点線形変換、参照/文字のせん断を拒否。変換角度はrad、unitsはpaper/real。剛体回転の対照で確認した文字種2/3/4/5と観測flag、mode0文字種3/flag8192寸法は倍率1の剛体移動/回転に限定対応し、角度以外の文字様式を保持する。mode0の補助欄は、座標が全部0（符号付きゼロを含む）なら保存値を変換せず保持する。補助線・補助点の全部に0でない座標がある寸法図形は（#73。寸法図形の反転は、文字の扱いの決まりで今までどおり拒否する）、Jw_cad 10.03.6と同じく、補助を移動の量（translation。基準点が動いた分）だけ動かし、回転・倍率・反転は当てない。補助の一部だけに座標があるものは拒否する。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。全円の開始角も剛体変換では保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L166)。

委譲先の有効引数：`transform_entities(indices, *, base_point=(0, 0), translation=(0, 0), rotation=0, scale_x=1, scale_y=1, units='paper', copy_entities=False)`（[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/transformations.py#L120)）。

### `CadDocument.copy_entities`

```python
CadDocument.copy_entities(indices, delta=(0, 0), *, units='paper', allow_protected=False)
```

選択要素の独立コピーを末尾へ追加し、delta分移動する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類。円ソリッドの検証済み全円/弓形も対象。空/重複/不正選択、未対応型、非有限移動を拒否。SXFの形0の寸法図形で、補助線・補助点の全部に0でない座標があるもの（Archicadの書き出しをJw_cadで保存し直したものなど）は、Jw_cad 10.03.6と同じく補助も寸法線と同じだけ動かす。一部だけに座標があるものは拒否する（#73）。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。元要素は保持し、定義は複写せず再利用する。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L172)。

```python
cad.copy_entities([0, 1], (100, 0), units='real')
```

### `CadDocument.align_two_points`

```python
CadDocument.align_two_points(indices, source_points, target_points, *, distance_tolerance, angle_tolerance, angle_units='rad', allow_scale=False, allow_protected=False)
```

実寸2点対から移動・回転を求め、許容値内の場合だけ原子的に適用する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。補助線・補助点に座標がある寸法図形（SXFの形0）は、補助を1点目が動いた分だけ動かし、回転・倍率は当てない（#73）。Jw_cadの「移動」で、基点を1点目、移動先を合わせる先の1点目にして、回転角・倍率を入れた操作と同じ形。距離許容mmと角度許容は必須。angle_units=rad/deg、結果は両単位と基線端部の角度許容変位mm。角度許容は対応点対の向きの差の上限。既定は倍率1、allow_scale=Trueだけ一様倍率補正。実寸専用。重複点・非有限値・許容超過・表現不能要素を拒否。補正有効でも元の距離差の許容判定を省略しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L177)。

### `CadDocument.rotate_entities`

```python
CadDocument.rotate_entities(indices, angle, *, allow_protected=False, **options)
```

基準点まわりに選択要素を回転する。copy=Trueで複写する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類の表現可能な変換のみ。円ソリッドは101・モード5/100・フラグ0/2048に限定し、特異変換と未検証の塗りを拒否。空/重複/不正選択、非有限値、ゼロ倍率、文字グリフ反転、制御文字、未観測文字種/flag、文字種付き文字/寸法の拡縮・反転、コード点線形変換、参照/文字のせん断を拒否。変換角度はrad、unitsはpaper/real。剛体回転の対照で確認した文字種2/3/4/5と観測flag、mode0文字種3/flag8192寸法は倍率1の剛体移動/回転に限定対応し、角度以外の文字様式を保持する。mode0の補助欄は、座標が全部0（符号付きゼロを含む）なら保存値を変換せず保持する。補助線・補助点の全部に0でない座標がある寸法図形は（#73。寸法図形の反転は、文字の扱いの決まりで今までどおり拒否する）、Jw_cad 10.03.6と同じく、補助を移動の量（translation。基準点が動いた分）だけ動かし、回転・倍率・反転は当てない。補助の一部だけに座標があるものは拒否する。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。全円の開始角も剛体変換では保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L189)。

委譲先の有効引数：`rotate_entities(indices, angle, *, base_point=(0, 0), units='paper', copy=False)`（[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/transformations.py#L164)）。

```python
cad.rotate_entities([0, 1], 0.5, copy=True)
```

### `CadDocument.reflect_entities`

```python
CadDocument.reflect_entities(indices, *, allow_protected=False, **options)
```

axis_pointを通るaxis_angle方向の軸で要素を反転する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類の表現可能な変換のみ。円ソリッドは101・モード5/100・フラグ0/2048に限定し、特異変換と未検証の塗りを拒否。空/重複/不正選択、非有限値、ゼロ倍率、文字グリフ反転、制御文字、未観測文字種/flag、文字種付き文字/寸法の拡縮・反転、コード点線形変換、参照/文字のせん断を拒否。変換角度はrad、unitsはpaper/real。剛体回転の対照で確認した文字種2/3/4/5と観測flag、mode0文字種3/flag8192寸法は倍率1の剛体移動/回転に限定対応し、角度以外の文字様式を保持する。mode0の補助欄は、座標が全部0（符号付きゼロを含む）なら保存値を変換せず保持する。補助線・補助点の全部に0でない座標がある寸法図形は（#73。寸法図形の反転は、文字の扱いの決まりで今までどおり拒否する）、Jw_cad 10.03.6と同じく、補助を移動の量（translation。基準点が動いた分）だけ動かし、回転・倍率・反転は当てない。補助の一部だけに座標があるものは拒否する。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。全円の開始角も剛体変換では保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L194)。

委譲先の有効引数：`reflect_entities(indices, *, axis_point=(0, 0), axis_angle=0, units='paper', copy=False)`（[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/transformations.py#L173)）。

### `CadDocument.scale_entities`

```python
CadDocument.scale_entities(indices, scale_x, scale_y=None, *, allow_protected=False, **options)
```

基準点まわりに拡大縮小する。scale_y省略時は等方倍率。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。既知9種類の表現可能な変換のみ。円ソリッドは101・モード5/100・フラグ0/2048に限定し、特異変換と未検証の塗りを拒否。空/重複/不正選択、非有限値、ゼロ倍率、文字グリフ反転、制御文字、未観測文字種/flag、文字種付き文字/寸法の拡縮・反転、コード点線形変換、参照/文字のせん断を拒否。変換角度はrad、unitsはpaper/real。剛体回転の対照で確認した文字種2/3/4/5と観測flag、mode0文字種3/flag8192寸法は倍率1の剛体移動/回転に限定対応し、角度以外の文字様式を保持する。mode0の補助欄は、座標が全部0（符号付きゼロを含む）なら保存値を変換せず保持する。補助線・補助点の全部に0でない座標がある寸法図形は（#73。寸法図形の反転は、文字の扱いの決まりで今までどおり拒否する）、Jw_cad 10.03.6と同じく、補助を移動の量（translation。基準点が動いた分）だけ動かし、回転・倍率・反転は当てない。補助の一部だけに座標があるものは拒否する。寸法の値の文字は変えない（Jw_cadは動かすと、その環境の寸法の設定で値を計算し直し、文字の位置・向きも置き直すことがある）。全円の開始角も剛体変換では保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L199)。

委譲先の有効引数：`scale_entities(indices, scale_x, scale_y=None, *, base_point=(0, 0), units='paper', copy=False)`（[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/transformations.py#L168)）。

### `CadDocument.import_group`

```python
CadDocument.import_group(path, source_group, target_group, *, sync_scale=False, sync_group_name=True, sync_layer_names=True, block_renames=None, settings_policy='strict', allow_protected=False)
```

別JWWの指定群を依存/全属性検証後に取り込む。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。取り込む群の直下のランダム線・倍長線（線種の番号11～19）の線・円・弧は、ほかの線種と同じくsettings_policyの決まりに従って取り込む。新しく作る定義の中の11～19は拒否し、先に前からある同じ定義を使い回すときは子を確かめない（#68）。補助線・補助点に座標がある寸法図形（SXFの形0）を、縮尺の違う群へ座標を換算して取り込むときは拒否する（#73）。同版のみ。取込み元か取込み先が、v600でクラスの版700（今のJw_cadのv6形式）の図面なら、変更前に拒否する（Ver.7.00形式に保存し直せば取り込める）。settings_policyはstrictが既定で全体設定差を拒否。明示destinationだけ同一性比較を外し、先の全体設定生バイト（未確定3バイト含む）を保持、源の要素属性番号は維持し見え方は先に従う。未定義色/線種番号は両方で事前拒否。計画には両設定ハッシュ/差を明記。sync_scale/sync_group_name/sync_layer_namesは独立bool。同名定義は番号以外の全内容一致だけ再利用、明示block_renames可。画像/新規入れ子/優先参照群変更/未知構造は全体拒否。文字種付き寸法はv700/mode0/補助線2点4のゼロ座標/同縮尺だけ。文字種1は根flag0,2で外側群だけ変更。文字種3は実測した属性の組み合わせ（根/線flag8192、文字flag16400/幅67/線種2、MSゴシック有限角（剛体回転の照合を含む）、宣言文字種3のサイズ/色一致、既定の観測ペン/補助属性）だけ、外側と文字の群を変更し、線/補助の群・全flagを保持。元/先の元縮尺が異なる場合はsync_scaleでも拒否。未観測の文字種/フラグ/様式・非ゼロ補助・定義内寸法・保持内包群設定の不一致は拒否。座標は原点位置を保持。文字種1は実図面で照合済み、文字種3はネイティブ21件対照と承認済みAPI1205件取込みのJWW全属性/DXF全数値/PDF受入れ合格。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L631)。

### `solve_two_point_alignment`

```python
solve_two_point_alignment(source_points, target_points, *, distance_tolerance, angle_tolerance, angle_units='rad', allow_scale=False)
```

実寸2点対の距離差と角度差、倍率候補を読取りだけで返す。

対応範囲・拒否条件：距離許容mmと角度許容は必須。angle_units=rad/deg、結果は両単位と基線端部の角度許容変位mm。角度許容は対応点対の向きの差の上限。既定は倍率1、allow_scale=Trueだけ一様倍率補正。実寸専用。重複点・非有限値・許容超過・表現不能要素を拒否。補正有効でも元の距離差の許容判定を省略しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/alignment.py#L24)。

## ブロック

### `CadDocument.add_block_definition`

```python
CadDocument.add_block_definition(name, entities, *, timestamp=0, compound_kind=None)
```

子モデルから名前付き定義を追加する。

対応範囲・拒否条件：新規入れ子定義は未対応。名前/子属性/日時uint32/符号化を検証。CadDocumentは非空。JwwDocumentは番号重複を拒否。compound_kindは1～4/None、既存印との二重指定を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L507)。

```python
definition = cad.add_block_definition('記号A', [Line((0, 0), (10, 0))], compound_kind=4)
```

### `CadDocument.place_block`

```python
CadDocument.place_block(def_number, position, *, layer_group=0, units='paper', allow_protected=False, **attributes)
```

既存定義への参照を位置・回転・縦横倍率付きで配置する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。位置は指定単位（JwwDocumentは紙面）、回転rad、倍率無次元。不存在番号・不正保存値は両入口で追加前拒否。確認済み参照style0/1/2/3/64/65/66/67は優先等の専用欄で、SXF線種にしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L567)。

```python
cad.place_block(definition.number, (20, 30), rotation=0.5)
```

### `CadDocument.block_reference_counts`

```python
CadDocument.block_reference_counts()
```

図面直下の参照を表示名別に集計する。定義内参照は重複加算しない。

対応範囲・拒否条件：直下参照のみ、表示名で集計。未解決定義参照を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L583)。

### `CadDocument.replace_entities_with_block`

```python
CadDocument.replace_entities_with_block(indices, name, *, allow_protected=False, **options)
```

選択要素を定義＋参照へ原子的に置換し、同名定義は形状・属性一致時だけ再利用する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。正倍率、基準点/回転、混在属性、優先切替を扱う。空/重複選択、入れ子/制御・せん断文字、未観測bit2組合せ、同名複数定義/形状属性不一致を変更前に拒否。match_toleranceは0～1e-6紙面mm。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L588)。

委譲先の有効引数：`replace_entities_with_block(indices, name, *, base_point=(0, 0), rotation=0, scale_x=1, scale_y=1, layer_group=None, layer=None, layer_priority=True, reuse_existing=True, compound_kind=4, units='paper', match_tolerance=1e-08)`（[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/block_operations.py#L108)）。

```python
cad.replace_entities_with_block([0, 1], '記号A', base_point=(0, 0), layer_priority=True)
```

### `CadDocument.get_block_layer_priority`

```python
CadDocument.get_block_layer_priority(index: int)
```

通常参照の確認済みレイヤ優先ビットを読む。

対応範囲・拒否条件：BLOCK・pen_style0/1/2/3/64/65/66/67・幅0・flag0のみ。未知属性は拒否。enabledはbool。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L594)。

### `CadDocument.set_block_layer_priority`

```python
CadDocument.set_block_layer_priority(index: int, enabled: bool, *, allow_protected=False)
```

確認済み参照の優先ビット0x40だけ切り替え、定義と他属性を保持する。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。BLOCK・pen_style0/1/2/3/64/65/66/67・幅0・flag0のみ。未知属性は拒否。enabledはbool。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L605)。

### `JwwDocument.add_block_definition`

```python
JwwDocument.add_block_definition(name, entities, *, number=None, timestamp=0, compound_kind=4)
```

子モデルから名前付き定義を追加する。

対応範囲・拒否条件：新規入れ子定義は未対応。名前/子属性/日時uint32/符号化を検証。CadDocumentは非空。JwwDocumentは番号重複を拒否。compound_kindは1～4/None、既存印との二重指定を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L164)。

### `JwwDocument.add_block`

```python
JwwDocument.add_block(def_number, position, **attributes)
```

定義番号への参照モデルを追加する。

対応範囲・拒否条件：位置は指定単位（JwwDocumentは紙面）、回転rad、倍率無次元。不存在番号・不正保存値は両入口で追加前拒否。確認済み参照style0/1/2/3/64/65/66/67は優先等の専用欄で、SXF線種にしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/writer/template_document.py#L177)。

### `block_name_info`

```python
block_name_info(name: str)
```

末尾の内部印1～4を認識し、保存名・表示名・種別・認識状態を返す。

対応範囲・拒否条件：文字列のみ。印は末尾に1個かつ1～4のときだけ認識する。未知/重複印は元名保持のunrecognized。現行GUI意味を断定しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/block_names.py#L28)。

### `BlockReference`

```python
BlockReference(position: tuple[float, float], def_number: int, scale_x: float=1.0, scale_y: float=1.0, rotation: float=0.0, color: int=2, linetype: int=1, width: int=0, layer: int=0, layer_group: int=0, group: int=0, flag: int=0)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。位置は指定単位（JwwDocumentは紙面）、回転rad、倍率無次元。不存在番号・不正保存値は両入口で追加前拒否。確認済み参照style0/1/2/3/64/65/66/67は優先等の専用欄で、SXF線種にしない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/block_reference.py#L7)。

### `BlockDefinition`

```python
BlockDefinition(number: int, name: str, entities: list, timestamp: int=0, base: dict=None)
```

保存可能な子要素/参照/定義のモデルを構築する。

対応範囲・拒否条件：dataclass構築自体では検証せず、record生成・図面追加/保存時に検証する。新規入れ子定義は未対応。名前/子属性/日時uint32/符号化を検証。CadDocumentは非空。JwwDocumentは番号重複を拒否。compound_kindは1～4/None、既存印との二重指定を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/block_definition.py#L7)。

### `CadBlockDefinition.name_info`

```python
CadBlockDefinition.name_info
```

定義の保存名を変えず、表示名・内部印の認識状態を返すプロパティ。

対応範囲・拒否条件：文字列のみ。印は末尾に1個かつ1～4のときだけ認識する。未知/重複印は元名保持のunrecognized。現行GUI意味を断定しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/common_entities.py#L49)。

## 登録図形

### `JwsDocument.records`

```python
JwsDocument.records
```

登録図形の全生要素・全定義の深いコピーを返すプロパティ。

対応範囲・拒否条件：読込み時の保存生記録のコピー。返却値の変更で元モデルは変わらない。読取り後の任意編集をJWSへ保存するAPIはない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/jws.py#L36)。

### `JwsDocument.open`

```python
JwsDocument.open(path)
```

JWS専用ヘッダーと全要素/定義を損失なく読む。

対応範囲・拒否条件：JWS保存版230/351/420/600/700。230/700予約72bytesは業務実測パターンのみ。230の線幅欄は存在せず0で表す。JWK、未知クラス/末尾、切断、不正値・縮尺・範囲、未解決/循環/過深参照、本文往復不一致を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/jws.py#L41)。

```python
figure = JwsDocument.open('my_symbol.jws')
```

### `JwsDocument.from_bytes`

```python
JwsDocument.from_bytes(data, *, source=None)
```

JWS専用ヘッダーと本文をメモリから厳密に読み込む。

対応範囲・拒否条件：JWS保存版230/351/420/600/700。230/700予約72bytesは業務実測パターンのみ。230の線幅欄は存在せず0で表す。JWK、未知クラス/末尾、切断、不正値・縮尺・範囲、未解決/循環/過深参照、本文往復不一致を拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/jws.py#L46)。

### `JwsDocument.to_bytes`

```python
JwsDocument.to_bytes()
```

検証済み原ヘッダーと全保存要素・定義を再直列化してbytesを返す。

対応範囲・拒否条件：読取済み全記録を再直列化。未参照定義・文字原バイト・検証済み原ヘッダーを保持する。登録図形の編集・ヘッダー変更・ファイル上書きAPIではない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/jws.py#L129)。

### `JwsDocument.place_as_block`

```python
JwsDocument.place_as_block(document, name, position, *, layer_group=0, units='paper', layer=0, layer_priority=True)
```

保存基準点・元縮尺から実寸を保ち、CadDocumentへ定義と参照を配置する。

対応範囲・拒否条件：230/351/420/600は平坦、700は入れ子を1段へ平坦化して非空図形を新規名へ配置。円ソリッド101の弓形/全円を追加し、700葉フラグは手元の図面6枚の値＋Jw_cadで保存した対照4組だけを許可する。全版で重複名、未観測bit2・他フラグ、未検証の円ソリッド塗り、未確認文字変換・せん断、ゼロ倍率、展開上限超過等を変更前に拒否。未参照定義は配置先に輸入しない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/reader/jws.py#L141)。

```python
figure.place_as_block(cad, '登録A', (1000, 2000), units='real')
```

## 要約出力

### `CadDocument.summary`

```python
CadDocument.summary()
```

レイヤ別件数、文字全文、寸法文字、定義と参照を区別した要約を辞書で返す。同梱の画像は、embedded_images（名前・形式・幅・高さ・trailing_bytes・notes・verified）。

対応範囲・拒否条件：直下と定義内を分離。設定込みモデル、非有限値、不正層/群、未解決参照/重複定義を拒否。write_summaryは同名出力を拒否し、NaN禁止・不完全CP932はJSONエスケープで保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L478)。

### `CadDocument.write_summary`

```python
CadDocument.write_summary(path)
```

要約を再現可能なJSONとして新規ファイルへ出力する。

対応範囲・拒否条件：直下と定義内を分離。設定込みモデル、非有限値、不正層/群、未解決参照/重複定義を拒否。write_summaryは同名出力を拒否し、NaN禁止・不完全CP932はJSONエスケープで保持。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L482)。

```python
cad.write_summary('new_summary.json')
```

### `CadDocument.entity_counts`

```python
CadDocument.entity_counts
```

公開要素の種類別件数を返すプロパティ。定義内子要素は加算しない。

対応範囲・拒否条件：現在の公開entitiesだけ集計する。定義内子要素・既定で除外した設定要素は数えない。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L621)。

### `CadDocument.embedded_images`

```python
CadDocument.embedded_images
```

同梱の画像の形を返すプロパティ（名前・形式・幅・高さ・ビット数・ほどいた大きさ・圧縮した大きさ・SHA256・trailing_bytes・notes・verified）。

対応範囲・拒否条件：開いたときの図面の同梱の画像を返す（add_image・delete_image・replace_imageの保存前の変更は含まない。保存して開き直すと反映される）。verifiedは、Jw_cad 10.03.6の見本か実物で確かめた組み合わせならTrue。Falseの画像は、形式の決まりとしては正しいが、Jw_cadの出力として確かめていないことを示す注意で、拒否や保存の妨げにはならない。trailing_bytesは形式の終わりの後ろの余りのバイト数（ふつうは0）、notesは受け入れた注意の短い文のtuple（余り、大きさの欄の食い違い、TIFFの奇数の位置のIFD、JPEGの後ろに続く別のJPEG）。notesのある画像はverified=False。画像のない図面やv700以外では空のtuple。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L625)。

### `CadDocument.add_image`

```python
CadDocument.add_image(path, position, width, *, height=None, angle=0, transparent_color=(255, 255, 255), name=None, layer_group=0, layer=0, units='paper', allow_protected=False)
```

v700の図面に画像のファイルを同梱して入れる（#57）。画像を指す文字（`^@BM%temp%名前,幅,高さ,0,0,1,角度,R,G,B`）を1つ足して返し、保存のときに画像を末尾の最後に足す。positionは見えている画像の左下（unitsは位置だけに当てる）、幅・高さは紙面mm、角度は度、transparent_colorは透過色の赤・緑・青。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。v700だけ（v600・今のJw_cadのv6形式・古い版・rebro_schema0・include_metadata=Trueは拒否）。画像を指す文字に、透過色の欄がない形（名前の後の欄が6個。手元の図面に多い。どのJw_cadが書いた形かは分からない）が1つでもある図面は拒否する（Jw_cad 10.03.6の9個の形と混ざった図面は確かめていないため）。幅は必須（正の数）。高さを省くと画素の縦横の比から決める。数はJw_cadと同じく有効数字6けたで書き、指数の形になる値は拒否。角度は0以上360未満。名前は、Jw_cadの画像同梱の「相対パス」で図面と同じフォルダの画像を入れた形（BMPは`<名前>_bmp.bmp`、ほかは`<名前>.<拡張子>`）で、ファイルの場所は図面に入れない。name=で名前を指定できる（同じ決まりを当てる）。名前はCP932で書ける文字（外字の領域を除く）で、`\ / : * ? " < > | , ^ .`・制御文字・両端の空白は拒否。拡張子は`.bmp .jpg .png .gif .tif`（小文字）だけ。画像は読取りと同じ検査を当て、本体の形がJw_cadの見本で確かめた形でなければ拒否（24ビットのBMPか普通のJPEGに保存し直す案内つき）。形式の終わりの後ろの余りなどの注意（notes）は受け入れる。同じ中身（SHA256）の画像がすでにあれば、新しく入れずにその名前を指す（共有）。同じ名前（大文字小文字を区別しない）で中身が違えば拒否。画像は変換せず元のバイトのまま入れ、EXIFの向き（1以外）・位置の情報（GPSの欄）は計画の結果に注意を出すだけ（値は読まない）。gzipの見出しはJw_cadと同じ値（時刻0・XFL 0・OS 10・名前なし）だが、圧縮の本体はJw_cadと同じバイトにはならない（ほどいた中身は同じ）。トリミング（欄3〜5は0,0,1だけ）と文字の印flagの2は書かない。透過色で透けて表示されることと、印刷での画像の出方は確かめていない（VERIFICATION.mdの16）。import_groupとは一緒に使えない（どちらの順でも拒否）。画像の個数（256枚）と合計の大きさ（512MB）の上限は、入れるときに確かめる。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L660)。

### `CadDocument.delete_image`

```python
CadDocument.delete_image(index, *, allow_protected=False)
```

画像を指す文字を消す（#57）。保存のとき、どの文字（図面・ブロック定義・寸法の文字）からも指されなくなった画像を末尾から外す（Jw_cadで保存し直したときと同じ）。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。v700だけ。同梱の画像を指す`^@BM%temp%`の文字でなければ拒否。欄が9個（Jw_cad 10.03.6）の形と、6個（透過色の欄がない形）を受け付け、ほかの欄の数は拒否する（消すのに使うのは名前だけ。6個の形そのものをJw_cadで消して保存した見本はない）。トリミング済みやflag 2の画像も消せる。delete_entityで画像の文字を消したときは、今までどおり画像を末尾に残す（外すのはdelete_imageだけ）。共有の画像は、delete_imageとdelete_entityの順番によらず、保存のときにどの文字からも指されていなければ外す。原本にもともとあった、どの文字からも指されない画像は残す。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L672)。

### `CadDocument.replace_image`

```python
CadDocument.replace_image(index, path, *, name=None, keep_height=False, allow_protected=False)
```

画像を入れ替える（#57）。Jw_cadの結果と同じく、元の文字を消して新しい文字を本文の最後に足し、古い画像は指されなくなれば末尾から外し、新しい画像を末尾の最後に足す。位置・幅・角度・透過色・層・線色・グループは元の文字のまま（線種・文字の大きさ・書体は、Jw_cadが画像の文字に書く値）。高さは新しい画像の縦横の比から決め直す（keep_height=Trueなら元の高さ）。

対応範囲・拒否条件：保護「／」「×」の群・層の要素を変える・足す・消す・その群・層へ移す編集は、allow_protected=Trueのときだけ通す（保護の印は変えない。#146）。add_imageと同じ名前・画像の検査と、delete_imageと同じ文字の検査。透過色の欄がない形（欄6個）の画像を指す文字が1つでもある図面は拒否。元の画像がトリミング済み（欄3〜5が0,0,1でない）か、文字の印flagが0でなければ拒否。角度が0以上360未満でなければ拒否。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/model/document.py#L677)。

### `safe_edit.diff_report`

```python
safe_edit.diff_report(before, after)
```

元要素の変更/削除/追加の数と内容、定義の前後、層群/レイヤ名/縮尺のgroup_changesを返す。

対応範囲・拒否条件：編集前は読込み直後の一意なsource_indexが必要。未知/重複の元番号を拒否。名称/縮尺の変化は図形数と別に数える。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/safe_edit.py#L40)。

### `write_comparison`

```python
write_comparison(result, output)
```

独立図面の比較結果をローカルの新規JSONへ書き出す。

対応範囲・拒否条件：schema1比較結果だけ。.json以外/既存出力/非有限値を拒否。図面やレジストリへ書き込まない。保留も含むためcompleteを必ず確認する。

根拠：[ソース](https://github.com/tetsuo-m/jwwkit/blob/main/src/jwwkit/drawing_comparison.py#L441)。

```python
write_comparison(result, 'new_comparison.json')
```
