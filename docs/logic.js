// 画面とテストの両方から使う、検算と判断の部分。
// 画面で値を直したときに、その場で検算をやり直すためのもの。
// 検算の決まりと文面は、読み取りのプログラム(checks.py)と同じにしてある。
// ブラウザでは window.InvoiceLogic、Node.js では require で読み込む。
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.InvoiceLogic = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var OK = "OK", CHECK = "要確認", UNSUPPORTED = "対象外";

  function isNumber(value) { return typeof value === "number" && isFinite(value); }
  function yen(value) { return Math.trunc(value).toLocaleString("ja-JP") + "円"; }
  function isRegistration(value) { return /^T\d{13}$/.test(value || ""); }
  function clone(value) { return JSON.parse(JSON.stringify(value)); }

  function itemsSum(invoice) {
    return invoice.items.reduce(function (sum, item) { return sum + (isNumber(item.amount) ? item.amount : 0); }, 0);
  }

  // 税率ごとの小計から計算した消費税(税率が書かれていない行があれば null)
  function expectedTax(invoice) {
    var rates = [];
    invoice.items.forEach(function (item) {
      if (item.tax_rate && rates.indexOf(item.tax_rate) === -1) rates.push(item.tax_rate);
    });
    var complete = invoice.items.every(function (item) { return !!item.tax_rate; });
    if (!rates.length || !complete) return null;
    var tax = 0;
    rates.forEach(function (rate) {
      var base = invoice.items.reduce(function (sum, item) {
        return item.tax_rate === rate ? sum + (isNumber(item.amount) ? item.amount : 0) : sum;
      }, 0);
      tax += base * rate / 100;
    });
    return { value: tax, rates: rates.length };
  }

  function itemMatches(item) {
    if (!isNumber(item.quantity) || !isNumber(item.unit_price) || !isNumber(item.amount)) return null;
    return Math.abs(item.quantity * item.unit_price - item.amount) < 1;
  }

  // 確認事項の一覧(checks.py の check と同じ順番・同じ文面)
  function check(invoice) {
    var issues = [];
    if (!invoice.vendor) issues.push("取引先名を読み取れませんでした");
    if (!invoice.date) issues.push("請求日を読み取れませんでした");
    if (!invoice.number) issues.push("請求書番号を読み取れませんでした");
    if (!isRegistration(invoice.registration)) issues.push("登録番号(T+13桁)が見つかりません");
    if (!invoice.items.length) issues.push("明細を読み取れませんでした");
    if (!isNumber(invoice.total)) issues.push("合計を読み取れませんでした");

    invoice.items.forEach(function (item, index) {
      // 列があるのに値が空なら、読み取れていない(列そのものがない書類では知らせない)
      var columns = item.columns || [], missing = [];
      if (!isNumber(item.quantity) && columns.indexOf("quantity") !== -1) missing.push("数量");
      if (!isNumber(item.unit_price) && columns.indexOf("unit_price") !== -1) missing.push("単価");
      if (!isNumber(item.amount)) missing.push("金額");
      if (!item.tax_rate) missing.push("税率");
      if (missing.length) issues.push("明細" + (index + 1) + "行目: " + missing.join("・") + "を読み取れませんでした");
      if (itemMatches(item) === false) {
        issues.push("明細" + (index + 1) + "行目: 数量×単価(" + yen(item.quantity * item.unit_price) +
          ")と金額(" + yen(item.amount) + ")が合いません");
      }
    });
    if (!invoice.items.length) return issues;

    var sum = itemsSum(invoice);
    if (isNumber(invoice.subtotal) && invoice.subtotal !== sum) {
      issues.push("明細の合計(" + yen(sum) + ")と小計(" + yen(invoice.subtotal) + ")が合いません");
    }
    if (isNumber(invoice.tax)) {
      // 端数の処理は会社によって違うため、税率ごとに1円までの差は認める
      var expected = expectedTax(invoice);
      if (expected && Math.abs(expected.value - invoice.tax) > expected.rates) {
        issues.push("税率から計算した消費税(" + yen(Math.round(expected.value)) + ")と記載の消費税(" + yen(invoice.tax) + ")が合いません");
      }
    }
    if (isNumber(invoice.total)) {
      var base = isNumber(invoice.subtotal) ? invoice.subtotal : sum;
      if (isNumber(invoice.tax)) {
        var expectedTotal = base + invoice.tax;
        if (invoice.total !== expectedTotal) {
          var difference = invoice.total - expectedTotal;
          issues.push("小計+消費税(" + yen(expectedTotal) + ")と合計(" + yen(invoice.total) + ")が合いません(差額 " +
            (difference > 0 ? "+" : "-") + yen(Math.abs(difference)) + ")");
        }
      } else if (invoice.total !== base) {
        issues.push("明細の合計(" + yen(base) + ")と合計(" + yen(invoice.total) + ")が合いません");
      }
    }
    return issues;
  }

  // 同じ請求書が2回届いていないかを調べる(checks.py の find_duplicates と同じ決まり)。
  // 返すのは、ファイル名 → 確認事項の文。
  function duplicates(invoices) {
    var seen = {}, out = {};
    invoices.forEach(function (invoice) {
      if (!invoice.vendor || invoice.unreadable) return;
      var key, byNumber = !!invoice.number;
      if (byNumber) key = "n|" + invoice.vendor + "|" + invoice.number;
      else if (invoice.date && isNumber(invoice.total)) key = "t|" + invoice.vendor + "|" + invoice.date + "|" + invoice.total;
      else return;
      if (seen[key]) {
        out[invoice.file] = "同じ請求書がすでにあります(" + seen[key] + " と、取引先・" +
          (byNumber ? "請求書番号" : "請求日・合計") + "が同じ)";
      } else {
        seen[key] = invoice.file;
      }
    });
    return out;
  }

  // すべての書類の確認事項と判定を、今の値から作り直す
  function recheck(invoices) {
    var dup = duplicates(invoices);
    invoices.forEach(function (invoice) {
      if (invoice.unreadable) { invoice.status = UNSUPPORTED; return; }
      invoice.issues = check(invoice);
      if (dup[invoice.file]) invoice.issues.push(dup[invoice.file]);
      invoice.status = invoice.issues.length ? CHECK : OK;
    });
    return invoices;
  }

  // 画面に出す検算の式。数字を入れて、合っているかどうかを付ける
  function checkLines(invoice) {
    var lines = [];
    var sum = itemsSum(invoice);
    var rows = invoice.items.map(itemMatches);
    var known = rows.filter(function (r) { return r !== null; });
    if (known.length) {
      var bad = rows.filter(function (r) { return r === false; }).length;
      lines.push({ ok: bad === 0, text: "数量 × 単価 = 金額", detail: bad ? bad + "行が合いません" : known.length + "行すべて一致" });
    }
    if (isNumber(invoice.subtotal)) {
      lines.push({ ok: invoice.subtotal === sum, text: "明細の合計 = 小計", detail: yen(sum) + (invoice.subtotal === sum ? " = " : " ≠ ") + yen(invoice.subtotal) });
    }
    var expected = expectedTax(invoice);
    if (isNumber(invoice.tax) && expected) {
      var taxOk = Math.abs(expected.value - invoice.tax) <= expected.rates;
      lines.push({ ok: taxOk, text: "税率から計算した消費税 = 記載の消費税", detail: yen(Math.round(expected.value)) + (taxOk ? " = " : " ≠ ") + yen(invoice.tax) });
    }
    if (isNumber(invoice.total)) {
      var base = isNumber(invoice.subtotal) ? invoice.subtotal : sum;
      var want = isNumber(invoice.tax) ? base + invoice.tax : base;
      lines.push({
        ok: invoice.total === want,
        text: isNumber(invoice.tax) ? "小計 + 消費税 = 合計" : "明細の合計 = 合計",
        detail: yen(want) + (invoice.total === want ? " = " : " ≠ ") + yen(invoice.total)
      });
    }
    lines.push({
      ok: isRegistration(invoice.registration),
      text: "登録番号(T+13桁)",
      detail: invoice.registration || "見つかりません"
    });
    return lines;
  }

  var FILTERS = {
    all: function () { return true; },
    ok: function (i) { return i.status === OK; },
    check: function (i) { return i.status === CHECK; },
    unsupported: function (i) { return i.status === UNSUPPORTED; }
  };

  function normalize(text) { return String(text || "").toLowerCase().replace(/[\s　]+/g, ""); }

  function filterInvoices(invoices, filter, query) {
    var test = FILTERS[filter] || FILTERS.all;
    var q = normalize(query);
    return invoices.filter(function (i) {
      return test(i) && (!q || normalize(i.vendor).indexOf(q) !== -1 || normalize(i.number).indexOf(q) !== -1 || normalize(i.file).indexOf(q) !== -1);
    });
  }

  function counts(invoices) {
    var out = {};
    Object.keys(FILTERS).forEach(function (key) { out[key] = invoices.filter(FILTERS[key]).length; });
    return out;
  }

  // 一覧の下に出す合計。対象外の書類と、合計が読めていない書類は数えない
  function grandTotal(invoices) {
    return invoices.reduce(function (sum, i) { return i.unreadable || !isNumber(i.total) ? sum : sum + i.total; }, 0);
  }

  var ITEM_FIELDS = ["ファイル名", "取引先", "請求書番号", "請求日", "登録番号", "品名", "数量", "単位", "単価", "金額", "税率", "判定"];

  function text(value) { return value === null || value === undefined ? "" : String(value); }

  // 明細のCSV(1行=明細1行)。読み取りのプログラムが書き出すものと、同じ列・同じ並び
  function itemRows(invoices) {
    var rows = [];
    invoices.forEach(function (invoice) {
      invoice.items.forEach(function (item) {
        rows.push([
          invoice.file, invoice.vendor, invoice.number, invoice.date, invoice.registration,
          item.name, text(item.quantity), item.unit || "", text(item.unit_price), text(item.amount),
          item.tax_rate ? item.tax_rate + "%" : "", invoice.status
        ]);
      });
    });
    return rows;
  }

  function toCsv(header, rows) {
    var cell = function (value) {
      var s = text(value);
      // 表計算ソフトで式として動かないよう、記号で始まる文字には ' を付ける
      if (/^[=+\-@\t\r\n]/.test(s) && !/^[+-]?\d+(\.\d+)?$/.test(s)) s = "'" + s;
      return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    return "﻿" + [header].concat(rows).map(function (row) { return row.map(cell).join(","); }).join("\n") + "\n";
  }

  // 入力欄の文字を数に直す(全角の数字・カンマ・円を受け付ける。空なら null)
  function toNumber(value) {
    var s = String(value == null ? "" : value).replace(/[０-９．－]/g, function (c) {
      return String.fromCharCode(c.charCodeAt(0) - 0xfee0);
    }).replace(/[,\s円¥￥]/g, "");
    if (s === "") return null;
    var n = Number(s);
    return isFinite(n) ? n : null;
  }

  return {
    OK: OK, CHECK: CHECK, UNSUPPORTED: UNSUPPORTED, ITEM_FIELDS: ITEM_FIELDS,
    yen: yen, clone: clone, itemsSum: itemsSum, itemMatches: itemMatches,
    check: check, duplicates: duplicates, recheck: recheck, checkLines: checkLines,
    filterInvoices: filterInvoices, counts: counts, grandTotal: grandTotal,
    itemRows: itemRows, toCsv: toCsv, toNumber: toNumber
  };
});
