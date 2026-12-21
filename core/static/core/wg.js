const WG = {
  band: {low:'#3ecf8e', moderate:'#ffd23f', high:'#ff8a30', critical:'#ff3b30'},
  conf: {l:'#8d98a5', n:'#ffb020', h:'#ff3b30'},
  STATE: null,
  tiles: {
    // Esri dark grey base map (no key needed). Satellite imagery is the second option.
    dark: () => L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', {maxZoom: 16, maxNativeZoom: 16, attribution: 'Tiles © Esri, HERE, Garmin, OpenStreetMap contributors'}),
    sat: () => L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {maxZoom: 17, maxNativeZoom: 17, attribution: 'Imagery © Esri'}),
  },
  map(el, state, base='dark') {
    const m = L.map(el, {zoomControl: false, attributionControl: true}).setView([30.1, 79.1], 8);
    L.control.zoom({position: 'bottomleft'}).addTo(m);
    m._base = WG.tiles[base]().addTo(m);
    L.polygon(state, {color: '#ff5a36', weight: 2, fill: false, dashArray: '6 5', opacity: .8}).addTo(m);
    m.fitBounds(L.polygon(state).getBounds(), {padding: [20, 20]});
    return m;
  },
  riskLayer(data) {
    const g = L.layerGroup();
    data.results.forEach(r => {
      const h = r.step;
      const rect = L.rectangle([[r.lat - h, r.lon - h], [r.lat + h, r.lon + h]],
        {color: WG.band[r.band], weight: 1, fillColor: WG.band[r.band], fillOpacity: r.band === 'low' ? .12 : .38});
      const why = r.drivers.map(d => `<span class="chip">${d.label}: ${d.value}</span>`).join('');
      rect.bindPopup(`<b>${r.district}</b><br><span class="pill ${r.band}">${r.band}</span> &nbsp;score ${(r.score*100).toFixed(1)}%<div class="chips">${why}</div>`);
      g.addLayer(rect);
    });
    return g;
  },
  fireLayer(data) {
    const g = L.layerGroup();
    data.results.forEach(d => {
      const hi = d.conf === 'h';
      const mk = hi
        ? L.marker([d.lat, d.lon], {icon: L.divIcon({className: '', html: '<div class="ping"></div>', iconSize: [22, 22]})})
        : L.circleMarker([d.lat, d.lon], {radius: 4 + Math.min(d.frp, 20) / 4, color: WG.conf[d.conf], fillColor: WG.conf[d.conf], fillOpacity: .7, weight: 1});
      mk.bindPopup(`<b>Hotspot · ${d.district}</b><br>${d.t}<br>Confidence: ${ {l:'low',n:'nominal',h:'high'}[d.conf] }<br>FRP: ${d.frp} MW<br>${d.lat.toFixed(4)}, ${d.lon.toFixed(4)}`);
      g.addLayer(mk);
    });
    return g;
  },
  chartDefaults() {
    Chart.defaults.color = '#8d98a5'; Chart.defaults.borderColor = '#222a33';
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
  },
};