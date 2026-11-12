// 구글 타임라인 JSON을 읽어 필요한 정보(경로·이동·방문)만 뽑는다.
// 집·회사 위치(userLocationProfile), 와이파이 등(rawSignals)은 읽지 않고 버린다.
// 지원: 폰에서 내보낸 형식(semanticSegments / iOS 배열), 예전 Records.json(locations).

function toLatLng(value) {
  if (value == null) return null;
  var m = String(value).match(/-?\d+(?:\.\d+)?/g);
  if (!m || m.length < 2) return null;
  var lat = parseFloat(m[0]), lng = parseFloat(m[1]);
  if (!(Math.abs(lat) <= 90 && Math.abs(lng) <= 180)) return null;
  return [lat, lng];
}

function toMs(value) {
  if (value == null) return null;
  var t = Date.parse(value);
  return isNaN(t) ? null : t;
}

function parseSegments(segments) {
  var paths = [], activities = [], visits = [];
  for (var i = 0; i < segments.length; i++) {
    var seg = segments[i];
    if (!seg || typeof seg !== "object") continue;
    var start = toMs(seg.startTime), end = toMs(seg.endTime);

    if (Array.isArray(seg.timelinePath)) {
      var pts = [];
      for (var j = 0; j < seg.timelinePath.length; j++) {
        var p = seg.timelinePath[j];
        var ll = toLatLng(p && p.point);
        if (!ll) continue;
        var t = p.time ? toMs(p.time) : null;
        if (t == null && start != null && p.durationMinutesOffsetFromStartTime != null) {
          t = start + parseFloat(p.durationMinutesOffsetFromStartTime) * 60000;
        }
        pts.push([ll[0], ll[1], t != null ? t : start]);
      }
      if (pts.length >= 2) paths.push({ start: start, end: end, points: pts });
    }

    if (seg.activity) {
      var a = toLatLng(seg.activity.start && seg.activity.start.latLng);
      var b = toLatLng(seg.activity.end && seg.activity.end.latLng);
      if (a && b) {
        activities.push({
          start: start, end: end,
          mode: seg.activity.topCandidate && seg.activity.topCandidate.type,
          points: [[a[0], a[1], start], [b[0], b[1], end]],
        });
      }
    }

    if (seg.visit) {
      var cand = seg.visit.topCandidate || {};
      var v = toLatLng(cand.placeLocation && (cand.placeLocation.latLng || cand.placeLocation));
      if (v) visits.push({ start: start, end: end, lat: v[0], lng: v[1], type: cand.semanticType || null });
    }
  }
  return { paths: paths, activities: activities, visits: visits };
}

function parseRecords(locations) {
  var pts = [];
  for (var i = 0; i < locations.length; i++) {
    var r = locations[i];
    if (r.latitudeE7 == null || r.longitudeE7 == null) continue;
    var t = r.timestamp ? toMs(r.timestamp) : (r.timestampMs ? parseInt(r.timestampMs, 10) : null);
    pts.push([r.latitudeE7 / 1e7, r.longitudeE7 / 1e7, t]);
  }
  pts.sort(function (x, y) { return (x[2] || 0) - (y[2] || 0); });
  var paths = [], cur = [];
  for (var k = 0; k < pts.length; k++) {
    if (cur.length && pts[k][2] != null && cur[cur.length - 1][2] != null &&
        pts[k][2] - cur[cur.length - 1][2] > 30 * 60000) {
      if (cur.length >= 2) paths.push({ start: cur[0][2], end: cur[cur.length - 1][2], points: cur });
      cur = [];
    }
    cur.push(pts[k]);
  }
  if (cur.length >= 2) paths.push({ start: cur[0][2], end: cur[cur.length - 1][2], points: cur });
  return { paths: paths, activities: [], visits: [] };
}

function parse(data) {
  var result;
  if (Array.isArray(data)) result = parseSegments(data);
  else if (data && Array.isArray(data.semanticSegments)) result = parseSegments(data.semanticSegments);
  else if (data && Array.isArray(data.locations)) result = parseRecords(data.locations);
  else throw new Error("UNSUPPORTED");

  // 이동 경로(timelinePath)가 이미 있는 시간대의 activity 직선은 중복이므로 제외한다.
  var BUCKET = 10 * 60000, covered = {};
  result.paths.forEach(function (p) {
    if (p.start == null || p.end == null) return;
    for (var b = Math.floor(p.start / BUCKET); b <= Math.floor(p.end / BUCKET); b++) covered[b] = true;
  });
  result.activities = result.activities.filter(function (a) {
    if (a.start == null || a.end == null) return false;
    for (var b = Math.floor(a.start / BUCKET); b <= Math.floor(a.end / BUCKET); b++) if (covered[b]) return false;
    return true;
  });

  var min = Infinity, max = -Infinity;
  [result.paths, result.activities, result.visits].forEach(function (list) {
    list.forEach(function (x) {
      if (x.start != null && x.start < min) min = x.start;
      var e = x.end != null ? x.end : x.start;
      if (e != null && e > max) max = e;
    });
  });
  if (!isFinite(min) || !isFinite(max)) throw new Error("EMPTY");
  result.minT = min;
  result.maxT = max;
  return result;
}

self.onmessage = async function (e) {
  try {
    var text = await e.data.text();
    var data;
    try { data = JSON.parse(text); } catch (err) { throw new Error("INVALID_JSON"); }
    text = null;
    var result = parse(data);
    result.ok = true;
    self.postMessage(result);
  } catch (err) {
    self.postMessage({ ok: false, error: err.message });
  }
};
