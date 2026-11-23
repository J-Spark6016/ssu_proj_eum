// 홈 화면: 구글 타임라인 파일(또는 저장된 경로)로 내 이동 경로를 지도에 그리고, 경로 주변 습득물을 보여 준다.
//  - 타임라인 파일은 브라우저에서만 분석한다. 서버에는 사용자가 "경로 저장"을 누른 경로(단순화된 좌표)만 보낸다.
//  - 습득물은 현재 임시 샘플 데이터다. (서버: app/repositories/found_item_repository.py)
(function () {
  var openBtn = document.getElementById("journey-open");
  var dialog = document.getElementById("journey-dialog");
  if (!openBtn || !dialog || typeof dialog.showModal !== "function") return;

  var fileInput = document.getElementById("journey-file");
  var statusEl = document.getElementById("journey-status");
  var rangeEl = document.getElementById("journey-range");
  var startInput = document.getElementById("journey-start");
  var endInput = document.getElementById("journey-end");
  var showBtn = document.getElementById("journey-show");
  var savedSection = document.getElementById("journey-saved");
  var savedList = document.getElementById("journey-saved-list");
  var savedNote = document.getElementById("journey-saved-note");
  var caption = document.getElementById("journey-caption");
  var captionText = document.getElementById("journey-caption-text");
  var captionNote = document.getElementById("journey-caption-note");
  var saveBtn = document.getElementById("journey-save");
  var clearBtn = document.getElementById("journey-clear");
  var filterEl = document.getElementById("nearby-filter");
  var radiusSelect = document.getElementById("nearby-radius");
  var itemList = document.querySelector(".nearby-item-list");
  var emptyEl = document.querySelector(".nearby-empty");
  var itemsTitle = document.getElementById("nearby-items-title");
  var radiusLabel = document.getElementById("nearby-radius-label");

  var LOGIN_URL = "../auth/login.html";
  var DEFAULT_TITLE = itemsTitle.textContent, DEFAULT_EMPTY = emptyEl.textContent;
  var MODE_COLORS = { WALKING: "#16a34a", RUNNING: "#16a34a", CYCLING: "#9333ea", IN_BUS: "#0891b2", IN_SUBWAY: "#0891b2", IN_TRAIN: "#0891b2" };
  var VEHICLE_COLOR = "#f59e0b", OTHER_COLOR = "#64748b", ITEM_COLOR = "#ef4444";
  var MAX_VISITS = 300;

  var worker = null;
  var data = null;           // 분석된 타임라인 전체 결과
  var current = null;        // 지금 지도에 표시 중인 경로 { route, savedId, bounds }
  var overlays = [];         // 경로 선·방문 마커
  var itemMarkers = {};      // 습득물 id → 마커
  var itemCards = {};        // 습득물 id → 목록 카드
  var infoWindow = null;
  var activeInfo = null;
  var userLoc = window.eumUserLocation || null;  // 내 위치 { lat, lng, fallback }. 못 받으면 fallback: true(동작구 중심)
  var matchSeq = 0;          // 오래된 매칭 응답이 최신 화면을 덮어쓰지 않게 한다.
  window.eumJourney = { get route() { return current && current.route; } };

  // ── 공통 도우미 ──────────────────────────────────────────────
  function setStatus(text, isError) {
    statusEl.textContent = text || "";
    statusEl.classList.toggle("is-error", !!isError);
  }
  function pad(n) { return n < 10 ? "0" + n : "" + n; }
  function dateStr(ms) { var d = new Date(ms); return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function dayStart(str) { var p = str.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]).getTime(); }
  function timeStr(ms) { var d = new Date(ms); return (d.getMonth() + 1) + "/" + d.getDate() + " " + pad(d.getHours()) + ":" + pad(d.getMinutes()); }
  function round5(n) { return Math.round(n * 1e5) / 1e5; }
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }
  function loginLink(prefix) {
    var frag = document.createDocumentFragment();
    frag.appendChild(document.createTextNode(prefix));
    var a = el("a", null, "로그인");
    a.href = LOGIN_URL;
    frag.appendChild(a);
    return frag;
  }
  function whenMap() {
    return (window.eumHomeMapReady || Promise.reject(new Error("NO_MAP"))).then(function (map) {
      return window.eumHomeMap || map;
    });
  }
  window.addEventListener("eum:mapreplaced", function (event) {
    var map = event.detail.map;
    overlays.forEach(function (overlay) { overlay.setMap(map); });
    Object.keys(itemMarkers).forEach(function (id) { itemMarkers[id].setMap(map); });
    if (infoWindow && activeInfo) infoWindow.open({ map: map, anchor: activeInfo, shouldFocus: false });
  });

  // ── 타임라인 파일 선택·분석 ──────────────────────────────────────
  openBtn.addEventListener("click", function () {
    dialog.showModal();
    refreshSaved();
  });

  fileInput.addEventListener("change", function () {
    var file = fileInput.files && fileInput.files[0];
    data = null;
    showBtn.disabled = true;
    rangeEl.hidden = true;
    if (!file) { setStatus(""); return; }
    setStatus("파일을 분석하고 있어요… (파일이 크면 시간이 걸려요)");
    if (worker) worker.terminate();
    try {
      worker = new Worker("../../static/js/workers/timeline-parser.js");
    } catch (err) {
      setStatus("이 환경에서는 파일을 분석할 수 없어요. 서버(python run.py)로 열어 주세요.", true);
      return;
    }
    worker.onmessage = function (e) { onParsed(e.data); };
    worker.onerror = function () { setStatus("파일을 분석하지 못했어요.", true); };
    worker.postMessage(file);
  });

  var PARSE_ERRORS = {
    INVALID_JSON: "JSON 파일이 아니거나 내용이 손상됐어요.",
    UNSUPPORTED: "지원하지 않는 형식이에요. 구글 지도 앱에서 내보낸 타임라인 파일인지 확인해 주세요.",
    EMPTY: "파일에서 이동 기록을 찾지 못했어요.",
  };

  function onParsed(result) {
    if (!result.ok) { setStatus(PARSE_ERRORS[result.error] || "파일을 분석하지 못했어요.", true); return; }
    data = result;
    var minDate = dateStr(result.minT), maxDate = dateStr(result.maxT);
    startInput.min = endInput.min = minDate;
    startInput.max = endInput.max = maxDate;
    var weekAgo = dateStr(dayStart(maxDate) - 6 * 86400000);
    endInput.value = maxDate;
    startInput.value = weekAgo < minDate ? minDate : weekAgo;
    rangeEl.hidden = false;
    showBtn.disabled = false;
    setStatus("기록 기간: " + minDate + " ~ " + maxDate + " · 보고 싶은 기간을 고르세요.");
  }

  // 가까운 점은 건너뛰어 점 수를 줄인다. (약 10m 이내) 지도에 그리는 것과 서버에 저장하는 것 모두 이 결과를 쓴다.
  function thin(points, from, to) {
    var out = [], last = null;
    for (var i = 0; i < points.length; i++) {
      var p = points[i];
      if (p[2] != null && (p[2] < from || p[2] > to)) continue;
      if (last) {
        var dLat = (p[0] - last[0]) * 111320;
        var dLng = (p[1] - last[1]) * 111320 * Math.cos(p[0] * Math.PI / 180);
        if (dLat * dLat + dLng * dLng < 100 && i !== points.length - 1) continue;
      }
      out.push([round5(p[0]), round5(p[1]), p[2] == null ? null : Math.round(p[2])]);
      last = p;
    }
    return out;
  }
  function overlaps(item, from, to) {
    var s = item.start, e = item.end != null ? item.end : item.start;
    return s != null && s <= to && e >= from;
  }

  // 분석된 파일에서 선택한 기간만 골라 화면·저장에 쓰는 경로 객체로 만든다.
  function buildRoute(from, to) {
    var route = { from: from, to: to, paths: [], activities: [], visits: [] };
    data.paths.forEach(function (p) {
      if (!overlaps(p, from, to)) return;
      var pts = thin(p.points, from, to);
      if (pts.length >= 2) route.paths.push(pts);
    });
    data.activities.forEach(function (a) {
      if (!overlaps(a, from, to)) return;
      route.activities.push({
        mode: a.mode || null,
        points: a.points.map(function (p) { return [round5(p[0]), round5(p[1]), p[2] == null ? null : Math.round(p[2])]; }),
      });
    });
    data.visits.filter(function (v) { return overlaps(v, from, to); }).slice(0, MAX_VISITS).forEach(function (v) {
      route.visits.push({ lat: round5(v.lat), lng: round5(v.lng), start: v.start, end: v.end, type: v.type });
    });
    return route;
  }

  // ── 지도에 경로 그리기 ───────────────────────────────────────────
  function colorFor(mode) {
    if (!mode) return OTHER_COLOR;
    if (MODE_COLORS[mode]) return MODE_COLORS[mode];
    return /VEHICLE|MOTORCYCLE|FLYING|FERRY/.test(mode) ? VEHICLE_COLOR : OTHER_COLOR;
  }

  function clearRouteOverlays() {
    overlays.forEach(function (o) { o.setMap(null); });
    overlays = [];
  }

  function drawRoute(map, route) {
    clearRouteOverlays();
    var bounds = new google.maps.LatLngBounds();
    var primary = getComputedStyle(document.documentElement).getPropertyValue("--color-primary").trim() || "#2563eb";

    function addLine(points, color) {
      var latLngs = points.map(function (p) { return { lat: p[0], lng: p[1] }; });
      latLngs.forEach(function (ll) { bounds.extend(ll); });
      overlays.push(new google.maps.Polyline({ map: map, path: latLngs, strokeColor: color, strokeOpacity: 0.85, strokeWeight: 4 }));
    }
    route.paths.forEach(function (pts) { addLine(pts, primary); });
    route.activities.forEach(function (a) { addLine(a.points, colorFor(a.mode)); });

    ensureInfoWindow();
    route.visits.forEach(function (v) {
      var pos = { lat: v.lat, lng: v.lng };
      bounds.extend(pos);
      var marker = new google.maps.Marker({
        position: pos, map: map, title: "방문한 곳",
        icon: { path: google.maps.SymbolPath.CIRCLE, scale: 6, fillColor: "#ffffff", fillOpacity: 1, strokeColor: primary, strokeWeight: 3 },
      });
      marker.addListener("click", function () {
        showInfo(marker, "방문 " + (v.start != null ? timeStr(v.start) : "") + (v.end != null ? " ~ " + timeStr(v.end) : "") + (v.type ? " · " + v.type : ""));
      });
      overlays.push(marker);
    });
    return overlays.length ? bounds : null;
  }

  function ensureInfoWindow() {
    if (infoWindow) return;
    infoWindow = new google.maps.InfoWindow();
    infoWindow.addListener("closeclick", function () { activeInfo = null; });
  }
  function showInfo(marker, title, subtitle) {
    ensureInfoWindow();
    activeInfo = marker;
    var box = el("div", "eum-map-info");
    box.style.fontSize = "13px";
    box.appendChild(el("strong", null, title));
    if (subtitle) { box.appendChild(el("br")); box.appendChild(document.createTextNode(subtitle)); }
    infoWindow.setContent(box);
    infoWindow.open({ map: marker.getMap(), anchor: marker });
  }

  function setNote(content) {
    captionNote.replaceChildren();
    if (content) captionNote.appendChild(typeof content === "string" ? document.createTextNode(content) : content);
  }
  function updateSaveButton() {
    var saved = !!(current && current.savedId);
    saveBtn.disabled = saved;
    saveBtn.textContent = saved ? "저장됨 ✓" : "경로 저장";
  }

  // 경로를 화면에 올리고(표시), 주변 습득물을 불러온다.
  function showRoute(route, savedId) {
    return whenMap().then(function (map) {
      var bounds = drawRoute(map, route);
      if (!bounds) { setStatus("선택한 기간에 이동 기록이 없어요.", true); return false; }
      current = { route: route, savedId: savedId || null, bounds: bounds };
      map.fitBounds(bounds, 48);
      captionText.textContent = "내 이동 경로 · " + dateStr(route.from) + " ~ " + dateStr(route.to) +
        " · 이동 " + (route.paths.length + route.activities.length) + "구간 · 방문 " + route.visits.length + "곳";
      caption.hidden = false;
      setNote("");
      updateSaveButton();
      applyMode();
      loadMatches();
      return true;
    });
  }

  function clearAll() {
    matchSeq++;
    clearRouteOverlays();
    clearItems();
    if (infoWindow) infoWindow.close();
    activeInfo = null;
    current = null;
    caption.hidden = true;
    setNote("");
    emptyEl.textContent = DEFAULT_EMPTY;
    applyMode();
    loadMatches(); // 경로를 지우면 내 위치 주변 습득물로 돌아간다.
  }
  clearBtn.addEventListener("click", clearAll);

  // ── 주변 습득물 (경로가 있으면 경로 주변, 없으면 내 위치 주변) ─────────────
  function applyMode() {
    if (current) {
      itemsTitle.textContent = "내 경로 주변 습득물";
      radiusLabel.textContent = "경로에서 반경";
      filterEl.hidden = false;
    } else if (userLoc) {
      itemsTitle.textContent = DEFAULT_TITLE;
      radiusLabel.textContent = userLoc.fallback ? "동작구 중심에서 반경" : "내 위치에서 반경";
      filterEl.hidden = false;
    } else {
      itemsTitle.textContent = DEFAULT_TITLE;
      filterEl.hidden = true;
    }
  }

  function clearItems() {
    Object.keys(itemMarkers).forEach(function (id) { itemMarkers[id].setMap(null); });
    itemMarkers = {};
    itemCards = {};
    itemList.replaceChildren();
  }

  function loadMatches() {
    var radius = +radiusSelect.value || 300;
    var request, origin;
    if (current) {
      request = current.savedId ? EumRoutes.matchesSaved(current.savedId, radius) : EumRoutes.matches(current.route, radius);
      origin = "경로";
    } else if (userLoc) {
      request = EumItems.nearby(userLoc.lat, userLoc.lng, radius);
      origin = userLoc.fallback ? "동작구 중심" : "내 위치";
    } else {
      return;
    }
    var seq = ++matchSeq;
    clearItems();
    emptyEl.textContent = "습득물을 찾는 중이에요…";
    request.then(function (res) {
      if (seq !== matchSeq) return;
      if (!res.ok) { emptyEl.textContent = res.message; return; }
      emptyEl.textContent = current ? "경로 주변에 습득물이 없어요." : DEFAULT_EMPTY;
      renderItems(res.items, origin, seq);
    });
  }
  radiusSelect.addEventListener("change", loadMatches);

  // 내 위치를 알게 되면(처음 화면) 경로를 보고 있지 않을 때만 내 주변 습득물을 띄운다.
  window.addEventListener("eum:located", function (e) {
    userLoc = e.detail;
    if (!current) { applyMode(); loadMatches(); }
  });
  if (userLoc) { applyMode(); loadMatches(); }

  // 목록(카드)은 바로 만들고, 지도 핀은 지도가 준비되면 붙인다.
  function renderItems(items, origin, seq) {
    items.forEach(function (item) {
      var card = el("li", "found-item-card");
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.appendChild(el("p", "found-item-category", item.status + " · " + item.category));
      card.appendChild(el("h4", "found-item-title", item.title));
      card.appendChild(el("p", "found-item-location", item.placeName));
      card.appendChild(el("p", "found-item-date", "습득 " + timeStr(item.foundAtMs) + " · " + origin + "에서 약 " + item.distanceM + "m"));
      itemList.appendChild(card);
      itemCards[item.id] = card;
      card.addEventListener("click", function () { selectItem(item, true); });
      card.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectItem(item, true); }
      });
    });

    whenMap().then(function (map) {
      if (seq !== matchSeq) return; // 그 사이 다른 조회가 시작됐다면 핀을 붙이지 않는다.
      var bounds = current && current.bounds;
      items.forEach(function (item) {
        var pos = { lat: item.lat, lng: item.lng };
        if (bounds) bounds.extend(pos);
        var marker = new google.maps.Marker({
          position: pos, map: map, title: item.title,
          icon: { path: google.maps.SymbolPath.CIRCLE, scale: 9, fillColor: ITEM_COLOR, fillOpacity: 1, strokeColor: "#ffffff", strokeWeight: 3 },
        });
        marker.addListener("click", function () { selectItem(item, false); });
        itemMarkers[item.id] = marker;
      });
      if (bounds && items.length) map.fitBounds(bounds, 48); // 경로를 보고 있을 때만 화면을 맞춘다.
    }, function () { /* 지도를 못 불러와도 목록은 그대로 보여 준다. */ });
  }

  function selectItem(item, fromCard) {
    Object.keys(itemCards).forEach(function (id) { itemCards[id].classList.toggle("is-selected", +id === item.id); });
    var marker = itemMarkers[item.id], map = window.eumHomeMap;
    if (!marker || !map) return;
    if (fromCard) map.panTo(marker.getPosition());
    else itemCards[item.id].scrollIntoView({ block: "nearest", behavior: "smooth" });
    showInfo(marker, item.title, item.placeName);
  }

  // ── 경로 보기 / 저장 ─────────────────────────────────────────────
  showBtn.addEventListener("click", function () {
    if (!data) return;
    var from = dayStart(startInput.value);
    var to = dayStart(endInput.value) + 86400000 - 1;
    if (from > to) { setStatus("시작일이 종료일보다 늦어요.", true); return; }
    setStatus("지도에 그리는 중…");
    showRoute(buildRoute(from, to), null).then(function (ok) {
      if (ok) { setStatus(""); dialog.close(); }
    }).catch(function () {
      setStatus("지도를 불러오지 못했어요. API 키 설정과 인터넷 연결을 확인해 주세요.", true);
    });
  });

  saveBtn.addEventListener("click", function () {
    if (!current || current.savedId) return;
    var route = current.route;
    saveBtn.disabled = true;
    setNote("저장하는 중…");
    EumAuth.me().then(function (me) {
      if (!me.ok) { setNote(loginLink("로그인하면 경로를 저장할 수 있어요. ")); updateSaveButton(); return null; }
      return EumRoutes.save({
        name: dateStr(route.from) + " ~ " + dateStr(route.to) + " 경로",
        rangeStart: route.from, rangeEnd: route.to,
        paths: route.paths, activities: route.activities, visits: route.visits,
      }).then(function (res) {
        if (!res.ok) { setNote(res.message); updateSaveButton(); return; }
        if (current && current.route === route) {
          current.savedId = res.route.id;
          loadMatches(); // 이후 매칭은 저장된 경로로 한다.
        }
        setNote("저장했어요. 다음에는 '내 이동 경로 불러오기'에서 바로 불러올 수 있어요.");
        updateSaveButton();
      });
    });
  });

  // ── 저장된 경로 목록 ─────────────────────────────────────────────
  function refreshSaved() {
    savedSection.hidden = false;
    savedList.replaceChildren();
    savedNote.replaceChildren();
    savedNote.textContent = "불러오는 중…";
    EumAuth.me().then(function (me) {
      if (!me.ok) {
        savedNote.replaceChildren(loginLink("로그인하면 저장한 경로를 다시 불러올 수 있어요. "));
        return;
      }
      EumRoutes.list().then(function (res) {
        if (!res.ok) { savedNote.textContent = res.message; return; }
        savedNote.textContent = res.routes.length ? "" : "저장된 경로가 없어요.";
        res.routes.forEach(function (r) { savedList.appendChild(savedRow(r)); });
      });
    });
  }

  function savedRow(r) {
    var li = el("li");
    var info = el("span", "journey-saved-info");
    info.appendChild(el("span", null, r.name));
    info.appendChild(el("small", null, dateStr(r.rangeStart) + " ~ " + dateStr(r.rangeEnd) + " · " + r.createdAt.slice(0, 10) + " 저장"));
    var loadBtn = el("button", null, "불러오기");
    loadBtn.type = "button";
    loadBtn.addEventListener("click", function () {
      savedNote.textContent = "불러오는 중…";
      EumRoutes.get(r.id).then(function (res) {
        if (!res.ok) { savedNote.textContent = res.message; return; }
        var route = { from: res.route.rangeStart, to: res.route.rangeEnd, paths: res.route.paths, activities: res.route.activities, visits: res.route.visits };
        showRoute(route, r.id).then(function (ok) { if (ok) dialog.close(); })
          .catch(function () { savedNote.textContent = "지도를 불러오지 못했어요. API 키 설정과 인터넷 연결을 확인해 주세요."; });
      });
    });
    var delBtn = el("button", "is-danger", "삭제");
    delBtn.type = "button";
    delBtn.addEventListener("click", function () {
      if (!window.confirm("'" + r.name + "' 경로를 삭제할까요?")) return;
      EumRoutes.remove(r.id).then(function (res) {
        if (!res.ok) { savedNote.textContent = res.message; return; }
        if (current && current.savedId === r.id) { current.savedId = null; updateSaveButton(); loadMatches(); }
        refreshSaved();
      });
    });
    li.append(info, loadBtn, delBtn);
    return li;
  }
})();
