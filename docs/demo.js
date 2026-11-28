// 画面の演出:請求書を読み取っていく流れを再現する。
// 表示する値は、実際にPDFを読み取った結果(data/result.json)で、ここで作った値ではない。
(function () {
  "use strict";

  var STEP_MS = 300;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var timers = [];

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function yen(value) {
    return value === null || value === undefined ? "" : Number(value).toLocaleString("ja-JP") + "円";
  }

  // 確認事項の文面から、どの検算で引っかかったかを読み取る
  function checksOf(invoice) {
    var issues = invoice.issues.join(" ");
    var has = function (word) { return issues.indexOf(word) !== -1; };
    return [
      ["数量 × 単価 = 金額", !has("行目"), "が合いません"],
      ["明細の合計 = 小計", !has("明細の合計"), "が合いません"],
      ["消費税の計算", !has("税率から計算"), "が合いません"],
      ["小計 + 消費税 = 合計", !has("小計+消費税"), "が合いません"],
      ["登録番号(T+13桁)", !has("登録番号"), "が見つかりません"]
    ];
  }

  function later(fn, ms) { timers.push(setTimeout(fn, reduceMotion ? 0 : ms)); }

  function play(invoice) {
    timers.forEach(clearTimeout);
    timers = [];

    var stem = invoice.file.replace(/\.pdf$/i, "");
    var image = document.getElementById("sheet-image");
    image.src = "samples/" + encodeURIComponent(stem) + ".png";
    image.alt = "読み取る請求書(" + invoice.file + ")";

    var fields = [
      ["取引先", invoice.vendor],
      ["請求書番号", invoice.number],
      ["請求日", invoice.date],
      ["登録番号", invoice.registration],
      ["明細", invoice.items.length + "行"],
      ["合計", yen(invoice.total)]
    ];
    var list = document.getElementById("readout-fields");
    list.textContent = "";
    var rows = fields.map(function (field) {
      var row = el("div", "row is-hidden");
      row.appendChild(el("dt", "", field[0]));
      row.appendChild(el("dd", field[1] ? "" : "is-missing", field[1] || "見つからず"));
      list.appendChild(row);
      return row;
    });

    var checkList = document.getElementById("readout-checks");
    checkList.textContent = "";
    var checks = checksOf(invoice).map(function (check) {
      var item = el("li", (check[1] ? "ok" : "ng") + " is-hidden");
      item.appendChild(el("span", "mark", check[1] ? "✓" : "✕"));
      item.appendChild(el("span", "", check[0] + (check[1] ? "" : " " + check[2])));
      checkList.appendChild(item);
      return item;
    });

    var stamp = document.getElementById("stamp");
    stamp.hidden = true;
    stamp.className = "stamp";

    var beam = document.getElementById("beam");
    beam.classList.remove("is-running");
    void beam.offsetWidth; // 途中で切り替えたときも、最初から流し直す
    if (!reduceMotion) beam.classList.add("is-running");

    rows.forEach(function (row, index) {
      later(function () {
        rows.forEach(function (other) { other.classList.remove("is-fresh"); });
        row.classList.remove("is-hidden");
        row.classList.add("is-fresh");
      }, 500 + STEP_MS * index);
    });
    var afterFields = 500 + STEP_MS * rows.length;
    checks.forEach(function (item, index) {
      later(function () {
        rows.forEach(function (other) { other.classList.remove("is-fresh"); });
        item.classList.remove("is-hidden");
      }, afterFields + 220 * (index + 1));
    });
    later(function () {
      var ok = invoice.issues.length === 0;
      stamp.textContent = ok ? "検算済" : "要確認";
      stamp.className = "stamp is-in" + (ok ? " is-ok" : "");
      stamp.hidden = false;
    }, afterFields + 220 * (checks.length + 2));
  }

  document.addEventListener("app:ready", function (event) {
    var invoices = (event.detail.invoices || []).slice().sort(function (a, b) { return a.file.localeCompare(b.file); });
    if (!invoices.length || event.detail.mode !== "sample") return;

    var tabs = document.getElementById("scanner-tabs");
    invoices.forEach(function (invoice, index) {
      var button = el("button", "", invoice.vendor || invoice.file);
      button.type = "button";
      button.setAttribute("aria-pressed", String(index === 0));
      button.addEventListener("click", function () {
        tabs.querySelectorAll("button").forEach(function (other) {
          other.setAttribute("aria-pressed", String(other === button));
        });
        play(invoice);
      });
      tabs.appendChild(button);
    });
    document.getElementById("scanner").hidden = false;
    play(invoices[0]);
  });
})();
