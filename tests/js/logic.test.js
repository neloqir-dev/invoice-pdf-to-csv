const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Logic = require("../../docs/logic.js");

const published = () => JSON.parse(fs.readFileSync(path.join(__dirname, "../../docs/data/result.json"), "utf8")).invoices;
const base = () => ({
  file: "x.pdf", vendor: "A社", number: "N-1", date: "2026-01-01", due_date: "", registration: "T1234567890123",
  items: [
    { name: "りんご", quantity: 2, unit: "", unit_price: 100, amount: 200, tax_rate: 8 },
    { name: "箱", quantity: 1, unit: "", unit_price: 300, amount: 300, tax_rate: 10 },
  ],
  subtotal: 500, tax: 46, total: 546, issues: [], unreadable: "",
});

test("画面の検算は、読み取りのプログラムが出した確認事項と、同じ結果になる", () => {
  const invoices = published();
  const expected = invoices.map((i) => [i.file, i.status, i.issues]);
  Logic.recheck(invoices);
  assert.deepEqual(invoices.map((i) => [i.file, i.status, i.issues]), expected);
});

test("合っている請求書には、確認事項が出ない", () => {
  assert.deepEqual(Logic.check(base()), []);
  assert.ok(Logic.checkLines(base()).every((line) => line.ok));
});

test("読み取れなかった項目を、項目ごとに知らせる", () => {
  const invoice = Object.assign(base(), { vendor: "", date: "", number: "", registration: "", total: null });
  assert.deepEqual(Logic.check(invoice).slice(0, 5), [
    "取引先名を読み取れませんでした", "請求日を読み取れませんでした", "請求書番号を読み取れませんでした",
    "登録番号(T+13桁)が見つかりません", "合計を読み取れませんでした",
  ]);
});

test("数量×単価、明細の合計、消費税、合計のずれを見つける", () => {
  const a = base(); a.items[0].amount = 250;
  assert.deepEqual(Logic.check(a), [
    "明細1行目: 数量×単価(200円)と金額(250円)が合いません",
    "明細の合計(550円)と小計(500円)が合いません",
    "税率から計算した消費税(50円)と記載の消費税(46円)が合いません",
  ]);
  const b = base(); b.total = 1546;
  assert.deepEqual(Logic.check(b), ["小計+消費税(546円)と合計(1,546円)が合いません(差額 +1,000円)"]);
  const c = base(); c.tax = 47; // 端数の処理の違い(税率ごとに1円まで)は認める
  c.total = 547;
  assert.deepEqual(Logic.check(c), []);
});

test("消費税の記載がなければ、明細の合計と合計を比べる", () => {
  const invoice = Object.assign(base(), { tax: null, subtotal: null, total: 600 });
  assert.deepEqual(Logic.check(invoice), ["明細の合計(500円)と合計(600円)が合いません"]);
});

test("値を直すと、要確認が問題なしに変わる", () => {
  const invoices = published();
  const c = invoices.find((i) => i.file === "invoice_c_delivery_slip.pdf");
  assert.equal(c.status, "要確認");
  c.total = c.subtotal + c.tax;
  c.registration = "T1234567890123";
  Logic.recheck(invoices);
  assert.deepEqual([c.status, c.issues], ["OK", []]);
});

test("同じ請求書は、あとから来た方だけに確認事項を付ける。番号を直すと消える", () => {
  const invoices = published();
  const dup = Logic.duplicates(invoices);
  assert.deepEqual(Object.keys(dup), ["invoice_e_sent_twice.pdf"]);
  invoices.find((i) => i.file === "invoice_e_sent_twice.pdf").number = "INV-2026-1106";
  assert.deepEqual(Logic.duplicates(invoices), {});
});

test("対象外の書類は、検算もCSVも対象にしない", () => {
  const invoices = published();
  const d = invoices.find((i) => i.unreadable);
  Logic.recheck(invoices);
  assert.equal(d.status, "対象外");
  assert.deepEqual(Logic.counts(invoices), { all: 5, ok: 2, check: 2, unsupported: 1 });
  assert.equal(Logic.grandTotal(invoices), invoices.filter((i) => !i.unreadable).reduce((s, i) => s + i.total, 0));
});

test("しぼり込みと、さがす", () => {
  const invoices = published();
  assert.deepEqual(Logic.filterInvoices(invoices, "check", "").map((i) => i.file), ["invoice_c_delivery_slip.pdf", "invoice_e_sent_twice.pdf"]);
  assert.deepEqual(Logic.filterInvoices(invoices, "all", "デモ物流").map((i) => i.file), ["invoice_c_delivery_slip.pdf"]);
  assert.deepEqual(Logic.filterInvoices(invoices, "all", "inv-2026").length, 2);
});

test("画面から保存するCSVは、読み取りのプログラムが書き出したものと同じ中身になる", () => {
  const invoices = published().filter((i) => !i.unreadable);
  const csv = Logic.toCsv(Logic.ITEM_FIELDS, Logic.itemRows(invoices));
  const file = fs.readFileSync(path.join(__dirname, "../../docs/data/items.csv"), "utf8");
  // 数は、画面では 200、プログラムでは 200.0 と書かれることがあるので、数として比べる
  const parse = (text) => text.replace(/^﻿/, "").trim().split("\n").map((line) => line.split(",").map((c) => (c !== "" && !isNaN(Number(c)) ? String(Number(c)) : c)));
  assert.deepEqual(parse(csv), parse(file));
  assert.ok(csv.startsWith("﻿"));
});

test("CSVでは、カンマや引用符を囲み、式になる文字を無害にする", () => {
  const csv = Logic.toCsv(["a", "b"], [['お茶, 2L "特選"', "=SUM(A1)"], ["-100", "@x"]]);
  assert.equal(csv, '﻿a,b\n"お茶, 2L ""特選""",\'=SUM(A1)\n-100,\'@x\n');
});

test("入力欄の文字を数に直す", () => {
  assert.equal(Logic.toNumber("1,200円"), 1200);
  assert.equal(Logic.toNumber("１２００"), 1200);
  assert.equal(Logic.toNumber(""), null);
  assert.equal(Logic.toNumber("abc"), null);
});

test("公開している書類の画像と、読み取った場所の枠がそろっている", () => {
  for (const invoice of published()) {
    const stem = invoice.file.replace(/\.pdf$/, "");
    assert.ok(fs.existsSync(path.join(__dirname, "../../docs/samples", stem + ".png")), stem);
    assert.ok(fs.existsSync(path.join(__dirname, "../../docs/samples", invoice.file)), invoice.file);
    if (invoice.unreadable) { assert.deepEqual(invoice.boxes, {}); continue; }
    assert.equal(invoice.boxes.items.length, invoice.items.length);
  }
});

test("画面が使う部品が、ページにそろっている", () => {
  const html = fs.readFileSync(path.join(__dirname, "../../docs/index.html"), "utf8");
  const js = fs.readFileSync(path.join(__dirname, "../../docs/app.js"), "utf8");
  for (const m of js.matchAll(/\$\("([a-z-]+)"\)/g)) assert.ok(html.includes(`id="${m[1]}"`), m[1]);
});

test("登録番号の形がちがえば、検算の印と同じく、判定も要確認になる", () => {
  const invoice = Object.assign(base(), { registration: "T123" });
  Logic.recheck([invoice]);
  assert.deepEqual([invoice.status, invoice.issues], ["要確認", ["登録番号(T+13桁)が見つかりません"]]);
  assert.equal(Logic.checkLines(invoice).at(-1).ok, false);
});

test("列があるのに値が空なら知らせる。列そのものがない書類では知らせない", () => {
  const invoice = base();
  invoice.items[0].unit_price = null;
  assert.deepEqual(Logic.check(invoice), []);
  invoice.items[0].columns = ["quantity", "unit_price"];
  invoice.items[1].tax_rate = null;
  assert.deepEqual(Logic.check(invoice), ["明細1行目: 単価を読み取れませんでした", "明細2行目: 税率を読み取れませんでした"]);
});

test("タブや改行で始まる文字も、CSVで無害にする", () => {
  assert.equal(Logic.toCsv(["a"], [["\t=1"], ["-200"]]), "﻿a\n'\t=1\n-200\n");
});
