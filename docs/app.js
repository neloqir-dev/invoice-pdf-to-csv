// 結果の確認画面:data/result.json を読み込み、元の請求書と読み取り結果を並べて表示する
(function () {
  "use strict";

  var state = { invoices: [], filter: "all", mode: "" };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function number(value) {
    return value === null || value === undefined ? "" : Number(value).toLocaleString("ja-JP");
  }

  function yen(value) {
    return value === null || value === undefined ? null : number(value) + "円";
  }

  function addField(list, label, value) {
    list.appendChild(el("dt", "", label));
    var dd = el("dd", "");
    if (value) { dd.textContent = value; }
    else { dd.appendChild(el("span", "missing", "見つからず")); }
    list.appendChild(dd);
  }

  function buildPreview(invoice) {
    var stem = invoice.file.replace(/\.pdf$/i, "");
    var figure = el("figure", "preview");
    var img = document.createElement("img");
    img.src = "samples/" + encodeURIComponent(stem) + ".png";
    img.alt = "元の請求書の画像(" + invoice.file + ")";
    img.loading = "lazy";
    figure.appendChild(img);
    var caption = el("figcaption", "");
    var link = el("a", "", "元のPDFを開く");
    link.href = "samples/" + encodeURIComponent(invoice.file);
    link.target = "_blank";
    link.rel = "noopener";
    caption.appendChild(link);
    figure.appendChild(caption);

    var details = el("details", "preview-toggle");
    details.appendChild(el("summary", "", "元の請求書を表示"));
    details.appendChild(figure);
    // 広い画面では最初から開いておく
    if (window.matchMedia("(min-width: 860px)").matches) details.open = true;
    return details;
  }

  function buildTable(invoice) {
    var showUnit = invoice.items.some(function (i) { return i.unit; });
    var wrap = el("div", "table-wrap");
    var table = document.createElement("table");
    var head = document.createElement("tr");
    [["品名", ""], ["数量", "num"]].concat(showUnit ? [["単位", ""]] : [])
      .concat([["単価", "num"], ["金額", "num"], ["税率", "num"]])
      .forEach(function (column) {
        var th = el("th", column[1], column[0]);
        th.scope = "col";
        head.appendChild(th);
      });
    var thead = document.createElement("thead");
    thead.appendChild(head);
    table.appendChild(thead);

    var body = document.createElement("tbody");
    invoice.items.forEach(function (item) {
      var tr = document.createElement("tr");
      tr.appendChild(el("td", "item-name", item.name));
      tr.appendChild(el("td", "num", number(item.quantity)));
      if (showUnit) tr.appendChild(el("td", "", item.unit));
      tr.appendChild(el("td", "num", number(item.unit_price)));
      tr.appendChild(el("td", "num", number(item.amount)));
      tr.appendChild(el("td", "num", item.tax_rate ? item.tax_rate + "%" : ""));
      body.appendChild(tr);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    return wrap;
  }

  function buildCard(invoice) {
    var needsCheck = invoice.issues.length > 0;
    var card = el("article", "card invoice");
    if (state.mode === "sample") card.appendChild(buildPreview(invoice));

    var body = el("div", "");
    var head = el("div", "card-head");
    head.appendChild(el("h2", "", invoice.vendor || "取引先を読み取れませんでした"));
    head.appendChild(el("span", "badge " + (needsCheck ? "badge-check" : "badge-ok"), needsCheck ? "要確認" : "問題なし"));
    body.appendChild(head);
    body.appendChild(el("p", "file-name", invoice.file));

    var fields = el("dl", "fields");
    addField(fields, "請求書番号", invoice.number);
    addField(fields, "請求日", invoice.date);
    if (invoice.due_date) addField(fields, "支払期限", invoice.due_date);
    addField(fields, "登録番号", invoice.registration);
    body.appendChild(fields);

    if (invoice.items.length) body.appendChild(buildTable(invoice));

    var sums = el("dl", "sums");
    [["小計", invoice.subtotal, ""], ["消費税", invoice.tax, ""], ["合計", invoice.total, "grand"]].forEach(function (row) {
      if (row[1] === null || row[1] === undefined) return;
      sums.appendChild(el("dt", row[2], row[0]));
      sums.appendChild(el("dd", row[2], yen(row[1])));
    });
    if (sums.children.length) body.appendChild(sums);

    if (needsCheck) {
      body.appendChild(el("p", "issues-title", "確認事項"));
      var list = el("ul", "issues");
      invoice.issues.forEach(function (issue) { list.appendChild(el("li", "", issue)); });
      body.appendChild(list);
    } else {
      body.appendChild(el("p", "all-clear", "✓ 必要な項目がそろい、明細・消費税・合計の計算も合っています。"));
    }
    card.appendChild(body);
    return card;
  }

  function render() {
    var container = document.getElementById("cards");
    container.textContent = "";
    var shown = state.invoices.filter(function (invoice) {
      return state.filter === "all" || invoice.issues.length > 0;
    });
    shown.forEach(function (invoice) { container.appendChild(buildCard(invoice)); });
    document.getElementById("empty").hidden = shown.length > 0;
  }

  function setTile(id, count, unit) {
    var node = document.getElementById(id);
    node.textContent = String(count);
    node.appendChild(el("small", "", unit));
  }

  function renderSummary(result) {
    var check = state.invoices.filter(function (i) { return i.issues.length > 0; }).length;
    var items = state.invoices.reduce(function (sum, i) { return sum + i.items.length; }, 0);
    setTile("tile-total", state.invoices.length, "件");
    setTile("tile-ok", state.invoices.length - check, "件");
    setTile("tile-check", check, "件");
    setTile("tile-items", items, "行");
    document.getElementById("updated").textContent = result.processed_at ? "最終変換 " + result.processed_at : "";
    document.getElementById("sample-banner").hidden = result.mode !== "sample";
  }

  function bindControls() {
    document.querySelectorAll(".chip[data-filter]").forEach(function (chip) {
      chip.addEventListener("click", function () {
        state.filter = chip.dataset.filter;
        document.querySelectorAll(".chip[data-filter]").forEach(function (other) {
          other.setAttribute("aria-pressed", String(other === chip));
        });
        render();
      });
    });
  }

  fetch("data/result.json", { cache: "no-cache" }).then(function (r) {
    if (r.status === 404) return { invoices: [] };
    if (!r.ok) throw new Error("result.json: " + r.status);
    return r.json();
  }).then(function (result) {
    state.invoices = result.invoices || [];
    state.mode = result.mode || "";
    if (!state.invoices.length) {
      document.getElementById("updated").textContent = "";
      document.getElementById("no-data").hidden = false;
      document.querySelectorAll(".tiles, .controls, .legend").forEach(function (node) { node.hidden = true; });
      return;
    }
    // 要確認の請求書を先頭に並べる
    state.invoices.sort(function (a, b) { return (b.issues.length > 0) - (a.issues.length > 0); });
    renderSummary(result);
    bindControls();
    render();
    document.dispatchEvent(new CustomEvent("app:ready", { detail: result }));
  }).catch(function (error) {
    console.error(error);
    document.getElementById("updated").textContent = "";
    document.getElementById("load-error").hidden = false;
  });
})();
