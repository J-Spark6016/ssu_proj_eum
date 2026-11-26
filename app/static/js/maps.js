(() => {
  const center = { lat: 37.5124, lng: 126.9393 };
  let pending;

  function load() {
    if (window.google?.maps?.Map) return Promise.resolve(google.maps);
    if (pending) return pending;
    const key = window.EUM_CONFIG?.GOOGLE_MAPS_API_KEY?.trim();
    if (!key) return Promise.reject(new Error('지도 API 키가 설정되지 않았어요.'));

    pending = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      const timeout = setTimeout(fail, 12000);
      function fail() {
        clearTimeout(timeout);
        reject(new Error('지도를 불러오지 못했어요. 지도 API 키와 인터넷 연결을 확인해 주세요.'));
      }
      window.gm_authFailure = () => {
        fail();
        window.dispatchEvent(new Event('eum:maps-unavailable'));
      };
      window.eumMapsLoaded = async () => {
        try {
          const maps = google.maps;
          if (maps.importLibrary) {
            await Promise.all(['maps', 'marker', 'geocoding'].map((library) => maps.importLibrary(library)));
          }
          clearTimeout(timeout);
          resolve(maps);
        } catch {
          fail();
        }
      };
      script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&language=ko&region=KR&loading=async&callback=eumMapsLoaded`;
      script.async = true;
      script.onerror = fail;
      document.head.append(script);
    });
    return pending;
  }

  window.EumMaps = { load, center };
})();
