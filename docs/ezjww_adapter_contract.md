# ezjww窓口の内部契約

対象はezjww **0.7.15**（依存の範囲は`>=0.7.15,<0.7.16`。Issue #46で0.2.13から0.7.13に、Issue #117で0.7.14に、Issue #133で0.7.15に上げた。0.7.14と0.7.15で、手元の図面の全件の結果と、ezjwwの診断のコードの一覧が同じことを確かめた（VERIFICATION.mdの34）。小さな版でも読み方が変わることがあるので、版を上げるたびに手元の図面の全件で確かめてから範囲を広げる）。唯一の実行用窓口は `src/jwwkit/_ezjww_adapter.py` の `read_native_document(path)`。利用者向け公開APIではない。`src/jwwkit/reader/archive.py` と `src/jwwkit/writer/template_document.py` はこの窓口を使う。`template_document.py` は、同梱のテンプレートの読取り（`JwwDocument()`）では診断が1つでもあれば拒否し、図面からの写し（`JwwDocument.open`・`from_sample`）では `reader/archive.py` の `read_document()` を通したうえで、診断が1つでもあれば拒否するので、`BLOCK_LIST_TRUNCATED` のための見張りを別に置かない（Issue #117）。モデルの不要な直接importを除き、src内のezjww import/呼出しをこの1モジュールへ集約した。テストと開発監査の直接呼出しは独立した比較相手として維持する。

## 呼出し契約

- `ezjww.read_document(str(path))` を1回だけ呼ぶ。Pathでも文字列でも従来と同じstr変換を行う。
- 戻った**同一の辞書オブジェクト**を返す。浅い/深いコピー、型変換、キーの追加、文字復号、診断の正規化はしない。呼出し側は従来どおり辞書を更新できる。
- キーの削除は、下の「0.7.13で増えた欄の取り除き」に挙げた7つの欄だけを、その場で行う。それ以外のキーは削除しない。
- 例外を捕捉・再包装せず、その例外オブジェクトをそのまま伝播する。別Readerへの切替、再試行、部分成功の完全成功への変更はしない。
- importは従来どおり即時に行い、ezjwwを必須依存のままにする。
- 版の範囲はpyproject.tomlとrequirements.txtで指定する。公開試験`tests/test_ezjww_adapter.py`が、導入版がこの範囲の中であることと、窓口の結果の欄の名前が0.2.13と同じであることを確かめる。窓口に新たな版判定/型検証による実行時拒否は追加しない。契約違反をテストで検出する方式にして、既存の受理・拒否を変えない。

## 0.7.13で増えた欄の取り除き

0.7.13の結果には、0.2.13になかった次の7つの欄がある。窓口はこれだけを取り除き、照合・`read_document()`の限定の読取り・テンプレートの読取りのどれにも、0.2.13と同じ形の結果を渡す。jwwkitの公開の出力（`CadDocument.header`、照合を通った`read_document()`の結果など）は、これで変わらない（`read_document()`の限定の読取りは、下の注意のとおり変わることがある）。見せるかどうかは別のIssueで決める。

|欄|場所|
|---|---|
|`pens`・`line_types`・`text_presets`|header|
|`images`・`text_encoding`|結果の一番上|
|`image`|TEXTの要素（図面直下とブロック定義の中）|
|`base`|DIMENSIONの中のline・text・aux_lines・aux_points（0.2.13では欠けていた。残すと照合で比べる相手が増える）|

- 取り除いた欄を指す診断も取り除く。`diagnostics` のうち、`details.field` が上の欄そのもの、またはその下（欄の名前の直後が終わり・`.`・`[`）を指すものだけ。名前の始まりが同じなだけの別の欄（`header.pens_extra` など）は残す。リストは同じものの中身を変える。
  - 例：0.7.13は、ヘッダーの線種の表のSXFの名前がCP932として正しくないとき `header.line_types.sxf[n].name` の警告を出す。表を取り除くので、この警告も取り除く。レイヤ名の警告（`header.layer_groups[…]…`）は0.2.13と同じく残る。
  - 要素の中の欄（文字の`image`、寸法の中の`base`）を指す診断は、`entities[n]…`・`block_defs[n].entities[m]…` の形のものを取り除く。ただし、手元の図面（作者の手元にある、非公開の図面）の全件で見た要素の診断の場所は `entity.text.content` の形（番号なし）で、取り除いた欄を指すものは0件だった。この形の条件は念のためのもので、実物では確かめていない。
- 欄の名前は公開の見本で調べ、手元の図面の全件でもほかに増えた欄がないことを確かめた（Issue #46）。例外は診断の中の欄で、0.7.13だけが出す同梱の画像の読取りの診断（場所の欄なし）が2件の図面にあった。どちらもjwwkitが拒否するクラスの版0の図面で、利用者には見えない。
- 場所の欄がない診断は取り除かない。jwwkitが読める図面で出ると`CadDocument.diagnostics`に増え、`CadDocument`の保存（`header.`のCP932の警告のほかは診断があると止める）・テンプレート・`LegacyDocument`の保存が止まる。拒否の側に倒れる変化で、手元の図面の全件では0件だった。0.7.13の`IMAGE_LIST_TRUNCATED`もこの例だったが、Issue #124からは、診断に増やさずに開く時点で拒否する（下の「要素の一覧と画像の区間の切断」）。
- これ以外の知らない欄が増えたときは、捨てずに残す。公開試験の欄の名前の比べで気づける。
- 取り除いた後も、jwwkitが読めずezjwwが読めた図面では、`read_document()`の限定の読取りが返す要素が0.2.13と違うことがある。0.7.13が前より多く読めるためで、取り除きの対象ではない。

## 戻り値の契約

窓口が返すJWW辞書は次の8キー（0.2.13と同じ形）。以下の型/意味は0.2.13で調べた使用契約であり、0.7.13でも前からある欄の値が同じであることを手元の図面の全件で確かめた（Issue #46。違ったのは、0.2.13が要素を0個で返していた個数の書き方の図面と、上の画像の診断の2件だけ。詳しくはVERIFICATION.mdの13）。新しい版へ一般化しない。上の7つ以外の未知の追加キーが返った場合も、窓口は勝手に捨てない。

|キー|型|意味と利用|
|---|---|---|
|header|dict|版・メモ・用紙・書込み群・パレット・群/層の復号結果。モデルの原状態として保持し、群操作/不変監査/テンプレート比較に使う|
|entities|list[dict]|設定TEXTを含む図面直下の保存順の要素。定義内要素はここに混ぜない|
|block_defs|list[dict]|定義番号・名称・属性・参照状態・定義内要素。参照と定義の区別を維持|
|metadata_settings|list[dict]|設定TEXTの分類。entity_indexはentitiesの0始まり添字であり、通常図形を除外した後の公開番号ではない|
|block_def_names|dict[int,str]|定義番号から名前への表。低レベル結果として保持、現行モデルはこの表を直接利用しない|
|entity_counts|dict[str,int]|entities直下の種類別件数。設定TEXTを含み、定義内を足さない|
|validation|dict|ブロック参照の解決結果。モデル/テンプレートで未解決参照の拒否に使う|
|diagnostics|list[dict]|復号・切断等のnative診断。空であることと、部分読取りに診断があることを区別する|

### header

|項目|型|意味|
|---|---|---|
|version|int|保存版。ライブラリの通常JWW入口は観測済み600/700に限定|
|memo|str|メモの復号結果。原CStringの保持は別の独自Readerで行う|
|paper_size|int|用紙コード。ここで用紙サイズの単位換算をしない|
|write_layer_group|int|書込み群番号|
|palette|dictまたはNone|pen_colors（list[int]、10個の標準色COLORREF）、extended_colors（list[int]、257個またはNone）。個々の値を別の色番号へ変換しない|
|layer_groups|list[dict]、16個|各群はstate:int、write_layer:int、scale:float、protect:int、name:str、layers:list[dict]。scaleは縮尺分母。各16層はstate:int、protect:int、name:str|

nameはnativeの復号/表示用代替名を含むことがある。原保存名の空欄・不完全CP932・原バイトは独自の名称表で保持し、この辞書だけを原バイトの証明にしない。stateやprotectの意味をこの窓口で再解釈せず、既存の表示状態API/拒否規則へ渡す。

### 要素・定義

共通baseはgroup/pen_style/pen_color/pen_width/layer/layer_group/flag（全てint）。groupは曲線属性番号で、layer_groupと別。flagの意味を異なる種類へ一般化しない。保存座標は紙面mm、TEXTのangleは度、円弧の角度・BLOCK.rotationはrad。値・順序・表現はnativeのまま返す。POINT.angleをTEXT.angleと同じ規則へ変換しない。

|種類|使用する欄|
|---|---|
|LINE|start_x/start_y/end_x/end_y：float|
|CIRCLE/ARC|center_x/center_y/radius/start_angle/arc_angle/tilt_angle/flatness：float、is_full_circle：bool|
|POINT|x/y/angle/scale：float、is_temporary：bool、code：int|
|TEXT|始終点/size_x/size_y/spacing/angle：float、text_type：int、font_name/content：str|
|SOLID|point1～4のx/y：float、color：intまたはNone。頂点の保存順を入れ替えない|
|CIRCLE_SOLID|center_x/center_y/radius/flatness/tilt_angle/start_angle/arc_angle/solid_mode：float、color：intまたはNone。solid_modeの意味を塗り種別へ固定しない（円環では内半径）|
|BLOCK|ref_x/ref_y/scale_x/scale_y/rotation：float、def_number：int、block_name：strまたはNone（native追加欄）。scaleは無次元|
|DIMENSION|line/text：dict、sxf_mode：intまたはNone、aux_lines：2個のlist[dict]、aux_points：4個のlist[dict]。内包のbase/typeは欠けることがある（0.7.13が返す内包のbaseは窓口が取り除く）|
|block_defs内の定義|number：int、is_referenced：bool、name：str、base：dict、entities：list[dict]。定義timestampは公開していない|

独自wrapperは数値/属性/要素数をnativeと突き合わせるが、font_name/content/timestampは比較から除外し、内包base/typeのnative欠落も従来どおり許容する。その後entities/block_defsを原文字・内包属性・日時を保持する独自rawへ置換する。adapterはこの処理を引き受けず、順序や条件も変えない。

ブロック定義の数：ezjww 0.7.13までは、定義が10,000個を超える図面で`block_defs`を空のlistで返し、diagnosticsも出さなかった（0.2.13と0.7.13で確認。ezjww側のIssue #17）。0.7.14は全部の定義を返す（合成の図面の10,001・12,000・20,000個と、手元の図面の全件で確かめた。Issue #117）。独自wrapperは見張りとして、図面直下の照合の後、定義の照合の直前に「native定義0個かつraw定義が1個以上」を見分け、数に関係なく`RecordError`（`ezjww returned no block definitions`）で拒否する。nativeの定義を補ったり照合を外したりはしない。nativeが1個以上返して数が違うときは、従来の`Native/raw record count mismatch`のまま。公開試験`tests/test_block_definition_limit.py`は、ezjwwが10,000個を超える定義をまた返さなくなると落ちる。

定義の一覧の切断：ezjww 0.7.14は、定義の一覧を最後まで読めないとき、読めた所までの定義と、診断`BLOCK_LIST_TRUNCATED`（severity error）を返す。`read_document()`と`CadDocument.open`は、jwwkit自身の本文の読取りの後、照合の前に、この診断があれば`RecordError`（`Block definition list truncated`）で拒否する。jwwkitが読めずに`read_document()`の限定の読取りへ進むときも、ezjwwの結果を返す前に同じく拒否する（Issue #117）。途中までの定義を、照合にも限定の読取りにも渡さないため。jwwkit自身の読取りが、クラスの版の理由（まざりなど）で止まるときと、strict以外の読み方で止まるときは、今までどおりjwwkitの理由のまま拒否する。それ以外のstrictの読取りの失敗では、この切断の理由で拒否し、jwwkitが止まった理由を文に添える。窓口（adapter）は判断をしないので、この拒否は窓口ではなく`reader/archive.py`で行う。

要素の一覧と画像の区間の切断：ezjww 0.7.14は、要素の一覧を最後まで読めないとき、読めた所までの要素と、診断`ENTITY_LIST_TRUNCATED`（severity error）を返し、定義は読まない。v700の同梱の画像の区間を最後まで読めないときは、要素と定義を全部と、診断`IMAGE_LIST_TRUNCATED`（severity warning）を返す。どちらも、上の定義の一覧と同じ所・同じ順番で拒否する（`Entity list truncated`・`Image list truncated`。Issue #124）。#124の前は、jwwkitが読めない図面で`read_document()`の限定の読取りが、この結果を診断付きでそのまま返していた（同梱の見本を切った図面で、要素の一覧の19個、画像の区間の21個）。1つの結果に2つ以上あるときは、ezjwwが読む順（要素、定義、画像）で最初のものの理由で拒否する。

ファイルが途中で終わる図面（Issue #127）：jwwkit自身の読取りが、記録の途中でファイルの終わりに来て止まった図面は、ezjwwが切断の診断を返さなくても、`read_document()`の限定の読取りで返さずに`RecordError`（`File truncated: jwwkit could not read the file to the end (<jwwkitの理由>), so the drawing is refused`）で拒否する。ezjwwは、末尾の近くで切れた図面を、診断なしで読めた所まで返すことがあり（同梱の見本を切った図面で15個、合成の図面で3個）、それが全部かどうかを照合できないため。上の3つの切断の診断があるときは、そちらの理由が先に出る。ほかの理由で限定の読取りが返すときは、いつも診断を付ける（文字・寸法がないときは`jwwkit could not verify the drawing: <理由>`）。`read_document(path, allow_truncated=True)`（Issue #130）を渡し、jwwkitの読取りがファイルの終わりで止まったとき（と、個数の欄の直後で切れた図面と見分けられない上の2つの個数の確かめで止まったとき）に限り、この拒否と上の3つの切断の診断による拒否をせず、jwwkitが最後まで読み切った記録の数までのezjwwの結果を照合し、一致したjwwkitの記録だけを返す（ezjwwの結果をそのままは返さない。末尾の近くで切れた図面で、最後の定義を要素が欠けたまま診断なしで返すことがあるため）。`entity_counts`・`block_def_names`・`validation`・`metadata_settings`は、返す記録から数え直す（全部読めた同梱の見本166個で、数え直した値がezjwwの値と同じになることを確かめた）。窓口（adapter）は判断をしないので、これも`reader/archive.py`で行う。見分けは、jwwkitの読取りが記録を読む所（`Cursor.take`）で、残りのバイトより長く読もうとしたことだけによる。そのため、ファイルは切れていなくても、長さの欄が大きすぎる壊れ方も、この文で拒否される（拒否が強まる向き）。逆に、`take`の前に「残りのバイトが足りない」で止める所（要素の個数の欄の`Sequence count exceeds remaining record-tag capacity`、同梱の画像の枚数の`image count exceeds the remaining bytes`）は、既定（`allow_truncated=False`）ではこの見分けに入らず、今までどおり診断を付けて返す。負の長さ（長さの計算が壊れた形）も、ファイルの終わりではないので、この見分けに入らず、診断を付けて返す。限定の読取りの診断は、保存の可否を変えない（`JwwDocument.from_sample`・`LegacyDocument`は、`read_document()`の前に自分の読取りで止まるので、限定の読取りの結果を使わない）。

### 設定・参照検証・診断

- metadata_settingsの各項目はentity_index:int、key/value/raw:str。対応するentities[entity_index]はTEXTで、contentとrawが対応する。値を数値/boolへ勝手に変換せず、原文字で保持。設定キーを既知6種へ限定した新分類処理は追加しない。
- validationはtotal_references/resolved_references:int、unresolved_def_numbers:list[int]、has_unresolved:bool。未解決を空へ補正しない。nativeの参照検証結果は循環の安全性等すべてを保証する意味ではなく、既存の独自構造検査も維持する。
- diagnosticsのnative項目はcode/severity/message/action:str、details:dict。復号のdetailsはencoding/field、byte_offset/byte_length/replacement_characters:int、had_errors:bool等。切断ではbyte_offset/expected_entities/parsed_entities:int、error:str等。フィールドを省略/統一しない。
- 独自wrapperの補足失敗時には従来どおり文字列診断が追加される場合がある。これはadapterからのnative出力とは区別する。保存時は既知header CP932警告だけ限定許容、その他を拒否する既存処理を維持。

## 契約テストと変更しない境界

開発時に、呼出し窓口の集約、返却オブジェクトと追加欄の保持、例外の伝播と無再試行、v600/v700の読取り結果を照合した。公開フォルダの動作確認は [検証の方法と結果](../VERIFICATION.md) の手順で実行できる。

窓口追加によって読める版/クラス/スキーマ/フラグは増やさない。原ヘッダー保持・本文往復・Rebro明示読取り専用・未知拒否・上書き拒否は変更しない。
