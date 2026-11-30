// 確認の画面:data/result.json を読み込み、書類の一覧と、元の書類・読み取った内容を並べて表示する。
// 検算と判断は logic.js にあり、ここは表示と入力だけを受け持つ。
(function () {
  "use strict";
  var Logic = window.InvoiceLogic;

  var FIELDS = [
    { key: "vendor", label: "取引先(請求元)", type: "text" },
    { key: "number", label: "請求書番号", type: "text" },
    { key: "date", label: "請求日", type: "date" },
    { key: "due_date", label: "支払期限", type: "date" },
    { key: "registration", label: "登録番号", type: "text" },
    { key: "subtotal", label: "小計", type: "money" },
    { key: "tax", label: "消費税", type: "money" },
    { key: "total", label: "合計", type: "money" }
  ];
  var STATUS_CLASS = {};
  STATUS_CLASS[Logic.OK] = "ok"; STATUS_CLASS[Logic.CHECK] = "check"; STATUS_CLASS[Logic.UNSUPPORTED] = "unsupported";
  var STATUS_LABEL = {};
  STATUS_LABEL[Logic.OK] = "問題なし"; STATUS_LABEL[Logic.CHECK] = "要確認"; STATUS_LABEL[Logic.UNSUPPORTED] = "対象外";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var state = { invoices: [], original: {}, filter: "all", query: "", selected: null, mode: "" };

  function $(id) { return document.getElementById(id); }
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function money(value) { return typeof value === "number" ? value.toLocaleString("ja-JP") + "円" : "—"; }
  function current() { return state.invoices.filter(function (i) { return i.file === state.selected; })[0] || null; }
  function isEdited(invoice) {
    var a = Logic.clone(invoice), b = Logic.clone(state.original[invoice.file]);
    [a, b].forEach(function (x) { delete x.issues; delete x.status; delete x.boxes; });
    return JSON.stringify(a) !== JSON.stringify(b);
  }

  // ---------- 一覧 ----------
  function statusNode(invoice) {
    return el("span", "status status-" + STATUS_CLASS[invoice.status], STATUS_LABEL[invoice.status]);
  }

  function buildRow(invoice) {
    var li = el("li", "row-item");
    var button = el("button", "row is-" + STATUS_CLASS[invoice.status]);
    button.type = "button";
    button.setAttribute("aria-pressed", String(invoice.file === state.selected));
    button.appendChild(statusNode(invoice));
    var vendor = el("span", "row-vendor", invoice.vendor || "(読み取れませんでした)");
    vendor.appendChild(el("small", "", invoice.file));
    button.appendChild(vendor);
    button.appendChild(el("span", "row-number", invoice.number || "—"));
    button.appendChild(el("span", "row-date", invoice.date || "—"));
    button.appendChild(el("span", "row-total", invoice.unreadable ? "—" : money(invoice.total)));
    var note = el("span", "row-note");
    if (invoice.unreadable) note.textContent = "読み取れません";
    else if (invoice.issues.length) note.textContent = invoice.issues.length + "件";
    else note.textContent = "なし";
    if (!invoice.unreadable && isEdited(invoice)) note.appendChild(el("span", "fixed", "修正済"));
    button.appendChild(note);
    button.addEventListener("click", function () { select(invoice.file, true); });
    li.appendChild(button);
    return li;
  }

  function renderList() {
    var shown = Logic.filterInvoices(state.invoices, state.filter, state.query);
    var rows = $("rows");
    rows.textContent = "";
    shown.forEach(function (invoice) { rows.appendChild(buildRow(invoice)); });
    $("empty").hidden = shown.length > 0;
    var counts = Logic.counts(state.invoices);
    Object.keys(counts).forEach(function (key) { $("count-" + key).textContent = String(counts[key]); });
    var readable = state.invoices.filter(function (i) { return !i.unreadable; }).length;
    $("tray-total").textContent = state.invoices.length + "件のうち、読み取れた " + readable + "件の合計は " + money(Logic.grandTotal(state.invoices)) + " です。";
  }

  // ---------- 詳細 ----------
  function select(file, moveFocus) {
    state.selected = file;
    renderList();
    renderDetail(true);
    if (moveFocus) {
      var detail = $("detail");
      detail.focus({ preventScroll: true });
      detail.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
    }
  }

  function setStages(invoice) {
    var names = ["受け取り", "文字の取り出し", "項目の読み取り", "検算"];
    var stoppedAt = invoice.unreadable ? 1 : -1;
    var list = $("stages");
    list.textContent = "";
    names.forEach(function (name, index) {
      var cls = stoppedAt === -1 || index < stoppedAt ? "is-done" : index === stoppedAt ? "is-stopped" : "is-skipped";
      var li = el("li", cls, name);
      li.setAttribute("aria-label", name + (cls === "is-done" ? " 済み" : cls === "is-stopped" ? " ここで止まりました" : " 行っていません"));
      list.appendChild(li);
    });
  }

  // 元の書類の上に、読み取った場所の枠を重ねる
  function drawMarks(invoice, replay) {
    var marks = $("marks");
    marks.textContent = "";
    var boxes = invoice.boxes || {};
    var entries = [];
    FIELDS.forEach(function (field) { if (boxes[field.key]) entries.push([field.key, boxes[field.key]]); });
    (boxes.items || []).forEach(function (box, index) { if (box) entries.push(["item-" + index, box]); });
    entries.forEach(function (entry, order) {
      var mark = el("span", "mark");
      mark.dataset.key = entry[0];
      mark.style.left = (entry[1][0] * 100) + "%";
      mark.style.top = (entry[1][1] * 100) + "%";
      mark.style.width = (entry[1][2] * 100) + "%";
      mark.style.height = (entry[1][3] * 100) + "%";
      // 書類を開いたときだけ、上から順に枠が出る(読み取りの様子の再現)
      if (replay && !reduceMotion) mark.style.animationDelay = (order * 70) + "ms";
      else mark.style.animation = "none";
      marks.appendChild(mark);
    });
    $("paper-hint").hidden = entries.length === 0;
  }

  function focusMark(key) {
    var target = null;
    Array.prototype.forEach.call($("marks").children, function (mark) {
      var on = mark.dataset.key === key;
      mark.classList.toggle("is-on", on);
      if (on) target = mark;
    });
    $("paper").classList.toggle("is-focusing", !!target);
    return target;
  }

  function watch(node, key) {
    ["focusin", "mouseenter"].forEach(function (type) { node.addEventListener(type, function () { focusMark(key); }); });
    ["focusout", "mouseleave"].forEach(function (type) {
      node.addEventListener(type, function () {
        // 入力中の欄があれば、その枠を出したままにする
        var active = document.activeElement && document.activeElement.closest("[data-mark]");
        focusMark(active ? active.dataset.mark : null);
      });
    });
  }

  function onEdit() {
    Logic.recheck(state.invoices);
    renderList();
    renderDetail(false);
    renderExport();
  }

  function input(type, value, label, apply) {
    var node = document.createElement("input");
    node.type = type === "date" ? "date" : "text";
    if (type === "money" || type === "number") node.inputMode = "decimal";
    node.value = value === null || value === undefined ? "" : (type === "money" ? Number(value).toLocaleString("ja-JP") : String(value));
    node.setAttribute("aria-label", label);
    node.addEventListener("change", function () {
      apply(type === "money" || type === "number" ? Logic.toNumber(node.value) : node.value.trim());
      onEdit();
    });
    return node;
  }

  function renderDetail(replay) {
    var invoice = current();
    var detail = $("detail");
    if (!invoice) { detail.hidden = true; return; }
    // 作り直す前に、入力していた欄を覚えておく(直したあとも、同じ欄から続けられるように)
    var active = document.activeElement && document.activeElement.closest("#read [data-mark]");
    var activeKey = active ? active.dataset.mark : null;
    var activeIndex = active ? Array.prototype.indexOf.call(active.querySelectorAll("input, select"), document.activeElement) : -1;

    detail.hidden = false;
    detail.className = "detail is-" + STATUS_CLASS[invoice.status];
    $("detail-title").textContent = invoice.vendor || "読み取れなかった書類";
    $("detail-file").textContent = invoice.file;
    var stamp = $("stamp");
    stamp.textContent = invoice.status === Logic.OK ? "検算済" : STATUS_LABEL[invoice.status];
    stamp.className = "stamp stamp-" + STATUS_CLASS[invoice.status] + (replay && !reduceMotion ? " is-in" : "");
    setStages(invoice);

    var stem = invoice.file.replace(/\.pdf$/i, "");
    var image = $("paper-image");
    image.src = "samples/" + encodeURIComponent(stem) + ".png";
    image.alt = "元の書類の画像(" + invoice.file + ")";
    $("paper-link").href = "samples/" + encodeURIComponent(invoice.file);
    drawMarks(invoice, replay);

    $("unsupported").hidden = !invoice.unreadable;
    $("readable").hidden = !!invoice.unreadable;
    if (invoice.unreadable) {
      $("unsupported-reason").textContent = invoice.issues.join(" / ");
      return;
    }

    var fields = $("fields");
    fields.textContent = "";
    FIELDS.forEach(function (field) {
      var row = el("label", "field");
      row.dataset.mark = field.key;
      row.appendChild(el("span", "field-label", field.label));
      var value = invoice[field.key];
      var missing = value === "" || value === null || value === undefined;
      row.appendChild(input(field.type, value, field.label, function (next) { invoice[field.key] = next; }));
      // 支払期限は、書かれていない書類もある(確認事項にはしない)
      if (missing && field.key === "due_date") row.appendChild(el("span", "missing is-optional", "書類に書かれていません"));
      else if (missing) row.appendChild(el("span", "missing", "見つかりませんでした"));
      else if (!(invoice.boxes || {})[field.key]) row.appendChild(el("span", "missing", "場所は記録していません"));
      watch(row, field.key);
      fields.appendChild(row);
    });

    var items = $("items");
    items.textContent = "";
    var head = el("div", "item item-head");
    ["", "品名", "数量", "単価", "金額", "税率"].forEach(function (text) { head.appendChild(el("span", "", text)); });
    head.setAttribute("aria-hidden", "true");
    items.appendChild(head);
    invoice.items.forEach(function (item, index) {
      var row = el("div", "item");
      row.dataset.mark = "item-" + index;
      var match = Logic.itemMatches(item);
      var sign = el("span", "sign " + (match === false ? "sign-ng" : match === true ? "sign-ok" : "sign-na"),
        match === false ? "✕" : match === true ? "○" : "—");
      sign.setAttribute("role", "img");
      sign.setAttribute("aria-label", match === false ? "数量×単価と金額が合いません" : match === true ? "数量×単価と金額が合っています" : "検算できません");
      row.appendChild(sign);
      var n = (index + 1) + "行目の";
      var name = el("span", "item-name");
      name.appendChild(input("text", item.name, n + "品名", function (v) { item.name = v; }));
      row.appendChild(name);
      var qty = el("span", "item-qty");
      qty.appendChild(input("number", item.quantity, n + "数量", function (v) { item.quantity = v; }));
      if (item.unit) qty.appendChild(el("small", "", item.unit));
      row.appendChild(qty);
      var price = el("span", "item-price");
      price.appendChild(input("money", item.unit_price, n + "単価", function (v) { item.unit_price = v; }));
      row.appendChild(price);
      var amount = el("span", "item-amount");
      amount.appendChild(input("money", item.amount, n + "金額", function (v) { item.amount = v; }));
      row.appendChild(amount);
      var rate = el("span", "item-rate");
      var select = document.createElement("select");
      select.setAttribute("aria-label", n + "税率");
      [["", "—"], ["8", "8%"], ["10", "10%"]].forEach(function (option) {
        var o = el("option", "", option[1]);
        o.value = option[0];
        select.appendChild(o);
      });
      select.value = item.tax_rate ? String(item.tax_rate) : "";
      select.addEventListener("change", function () { item.tax_rate = select.value ? Number(select.value) : null; onEdit(); });
      rate.appendChild(select);
      row.appendChild(rate);
      watch(row, "item-" + index);
      items.appendChild(row);
    });
    if (!invoice.items.length) items.appendChild(el("p", "read-note", "明細を読み取れませんでした。"));

    var checks = $("checks");
    checks.textContent = "";
    Logic.checkLines(invoice).forEach(function (line) {
      var li = el("li", line.ok ? "is-ok" : "is-ng");
      li.appendChild(el("span", "sign " + (line.ok ? "sign-ok" : "sign-ng"), line.ok ? "○" : "✕"));
      li.appendChild(el("span", "check-text", line.text));
      li.appendChild(el("span", "check-detail", line.detail));
      checks.appendChild(li);
    });

    var issues = $("issues");
    issues.textContent = "";
    invoice.issues.forEach(function (issue) { issues.appendChild(el("li", "", issue)); });
    if (!invoice.issues.length) issues.appendChild(el("li", "is-none", "確認事項はありません。このまま取りこめます。"));
    $("issues-box").className = "issues" + (invoice.issues.length ? " has-issues" : "");
    $("edited").hidden = !isEdited(invoice);

    if (activeKey) {
      var again = document.querySelector('#read [data-mark="' + activeKey + '"]');
      var controls = again ? again.querySelectorAll("input, select") : [];
      if (controls[activeIndex]) { controls[activeIndex].focus(); focusMark(activeKey); }
    }
  }

  // ---------- CSV ----------
  function exportable() { return state.invoices.filter(function (i) { return !i.unreadable; }); }

  function renderExport() {
    var rows = Logic.itemRows(exportable());
    var head = $("preview-head");
    head.textContent = "";
    var tr = el("tr");
    Logic.ITEM_FIELDS.forEach(function (name) { tr.appendChild(el("th", "", name)).scope = "col"; });
    head.appendChild(tr);
    var body = $("preview-body");
    body.textContent = "";
    rows.slice(0, 5).forEach(function (row) {
      var line = el("tr");
      row.forEach(function (value) { line.appendChild(el("td", "", value)); });
      body.appendChild(line);
    });
    $("preview-note").textContent = "全 " + rows.length + "行のうち、先頭の " + Math.min(5, rows.length) + "行を表示しています。文字コードは、Excelでそのまま開ける形式(BOM付きUTF-8)です。";
  }

  function saveItems() {
    var csv = Logic.toCsv(Logic.ITEM_FIELDS, Logic.itemRows(exportable()));
    var url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    var a = document.createElement("a");
    a.href = url;
    a.download = "invoice-items.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function bind() {
    Array.prototype.forEach.call(document.querySelectorAll(".chip[data-filter]"), function (chip) {
      chip.addEventListener("click", function () {
        state.filter = chip.dataset.filter;
        Array.prototype.forEach.call(document.querySelectorAll(".chip[data-filter]"), function (other) {
          other.setAttribute("aria-pressed", String(other === chip));
        });
        renderList();
      });
    });
    $("search").addEventListener("input", function (event) { state.query = event.target.value; renderList(); });
    $("save-items").addEventListener("click", saveItems);
    $("reset").addEventListener("click", function () {
      var invoice = current();
      var index = state.invoices.indexOf(invoice);
      state.invoices[index] = Logic.clone(state.original[invoice.file]);
      onEdit();
    });
  }

  fetch("data/result.json", { cache: "no-cache" }).then(function (response) {
    if (response.status === 404) return { invoices: [] };
    if (!response.ok) throw new Error("result.json: " + response.status);
    return response.json();
  }).then(function (result) {
    state.invoices = result.invoices || [];
    state.mode = result.mode || "";
    if (!state.invoices.length) { $("no-data").hidden = false; return; }
    state.invoices.forEach(function (invoice) { state.original[invoice.file] = Logic.clone(invoice); });
    $("sample-banner").hidden = state.mode !== "sample";
    $("updated").textContent = result.processed_at ? "最終の読み取り " + result.processed_at : "";
    $("workspace").hidden = false;
    bind();
    // 最初は、確認が必要な書類を開いておく
    var first = state.invoices.filter(function (i) { return i.status === Logic.CHECK; })[0] || state.invoices[0];
    state.selected = first.file;
    renderList();
    renderDetail(true);
    renderExport();
  }).catch(function (error) {
    console.error(error);
    $("load-error").hidden = false;
  });
})();
