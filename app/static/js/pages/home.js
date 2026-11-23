// 홈 화면의 Google 지도.
// 기본 위치(서울 동작구)로 지도를 먼저 보여 주고, 브라우저 위치 정보를 받으면 그 위치로 옮긴다.
(function () {
  var DEFAULT_CENTER = { lat: 37.5124, lng: 126.9393 }; // 서울 동작구
  var ZOOM = 15;
  var container = document.getElementById("home-map-canvas");
  if (!container) return;

  var key = (window.EUM_CONFIG || {}).GOOGLE_MAPS_API_KEY;

  // 다른 스크립트(이동 경로 등)가 JavaScript API 지도가 준비되길 기다릴 수 있게 한다.
  var resolveMap, rejectMap;
  window.eumHomeMapReady = new Promise(function (resolve, reject) { resolveMap = resolve; rejectMap = reject; });
  window.eumHomeMapReady.catch(function () {});
  window.gm_authFailure = function () { rejectMap(new Error("AUTH_FAILURE")); };
  var userCenter = null;   // 위치 정보를 받으면 채워진다.
  var map = null;          // JavaScript API 지도
  var userMarker = null;
  var frame = null;        // 임베드 지도

  // ---- 임베드 지도 (API 키 없음) ----
  function embedUrl(center) {
    return "https://maps.google.com/maps?q=" + center.lat + "," + center.lng +
      "&z=" + ZOOM + "&hl=ko&output=embed";
  }
  function showEmbed(center) {
    if (!frame) {
      container.innerHTML = "";
      frame = document.createElement("iframe");
      frame.title = "내 주변 지도";
      frame.referrerPolicy = "no-referrer-when-downgrade";
      container.appendChild(frame);
    }
    frame.src = embedUrl(center);
  }

  // ---- JavaScript API 지도 (API 키 있음) ----
  function showMap(center) {
    if (!map) {
      // 추후 습득물 핀 추가 시 window.eumHomeMap을 사용한다.
      map = window.eumHomeMap = new google.maps.Map(container, {
        center: center,
        zoom: ZOOM,
        colorScheme: document.documentElement.getAttribute("data-theme") === "dark" ? "DARK" : "LIGHT",
        mapTypeControl: false,
        streetViewControl: false,
        fullscreenControl: false,
      });
      resolveMap(map);
    }
  }
  // colorScheme is immutable in Maps JS. Reattach existing overlays to a new map.
  window.addEventListener("eum:themechange", function () {
    if (!map) return;
    var previous = map;
    var center = previous.getCenter();
    var zoom = previous.getZoom();
    var heading = previous.getHeading();
    var tilt = previous.getTilt();
    map = null;
    showMap(center || userCenter || DEFAULT_CENTER);
    if (zoom != null) map.setZoom(zoom);
    if (heading != null) map.setHeading(heading);
    if (tilt != null) map.setTilt(tilt);
    window.eumHomeMapReady = Promise.resolve(map);
    if (userMarker) userMarker.setMap(map);
    window.dispatchEvent(new CustomEvent("eum:mapreplaced", { detail: { map: map, previous: previous } }));
    google.maps.event.clearInstanceListeners(previous);
  });
  function moveToUser() {
    if (!map || !userCenter) return;
    map.setCenter(userCenter);
    if (userMarker) { userMarker.setPosition(userCenter); return; }
    userMarker = new google.maps.Marker({
      position: userCenter,
      map: map,
      title: "내 위치",
      icon: {
        path: google.maps.SymbolPath.CIRCLE,
        scale: 8,
        fillColor: "#4285F4",
        fillOpacity: 1,
        strokeColor: "#ffffff",
        strokeWeight: 3,
      },
    });
  }

  // ---- 위치 정보 ----
  // 위치를 알게 되면(못 받으면 기본 위치로) 다른 스크립트가 쓸 수 있게 알린다.
  //   window.eumUserLocation = { lat, lng, fallback }, 이벤트 "eum:located"의 detail도 같은 값
  function announce(lat, lng, fallback) {
    window.eumUserLocation = { lat: lat, lng: lng, fallback: fallback };
    window.dispatchEvent(new CustomEvent("eum:located", { detail: window.eumUserLocation }));
  }

  function locate() {
    if (!navigator.geolocation) { setTimeout(function () { announce(DEFAULT_CENTER.lat, DEFAULT_CENTER.lng, true); }, 0); return; }
    navigator.geolocation.getCurrentPosition(
      function (pos) {
        console.info("[E:UM] 내 위치:", pos.coords.latitude, pos.coords.longitude, "정확도(m):", pos.coords.accuracy);
        userCenter = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        if (key) moveToUser(); else showEmbed(userCenter);
        announce(userCenter.lat, userCenter.lng, false);
      },
      function (err) {
        console.warn("[E:UM] 위치 정보를 가져오지 못해 기본 위치를 사용합니다:", err.code, err.message);
        announce(DEFAULT_CENTER.lat, DEFAULT_CENTER.lng, true);
      },
      { enableHighAccuracy: false, timeout: 30000, maximumAge: 5 * 60 * 1000 }
    );
  }

  if (!key) {
    rejectMap(new Error("NO_KEY"));
    showEmbed(DEFAULT_CENTER);
    locate();
    return;
  }

  window.initHomeMap = function () {
    showMap(userCenter || DEFAULT_CENTER);
    moveToUser();
  };
  var script = document.createElement("script");
  script.src = "https://maps.googleapis.com/maps/api/js?key=" + encodeURIComponent(key) +
    "&language=ko&region=KR&callback=initHomeMap";
  script.async = true;
  script.onerror = function () { rejectMap(new Error("LOAD_FAILED")); key = ""; showEmbed(userCenter || DEFAULT_CENTER); };
  document.head.appendChild(script);
  locate();
})();
