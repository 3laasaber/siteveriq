// IronEye Engine 04: Performance Intelligence — browser-side observer.
// Collects Core Web Vitals and resource metrics from the current page.
(() => {
  const result = {
    url: location.href,
    timestamp: Date.now(),
    metrics: {},
    resources: [],
    timing: {},
  };

  // Navigation Timing API (page load breakdown)
  try {
    const nav = performance.getEntriesByType("navigation")[0];
    if (nav) {
      result.timing = {
        dns: Math.round(nav.domainLookupEnd - nav.domainLookupStart),
        tcp: Math.round(nav.connectEnd - nav.connectStart),
        tls: Math.round(nav.secureConnectionStart > 0 ? nav.connectEnd - nav.secureConnectionStart : 0),
        ttfb: Math.round(nav.responseStart - nav.requestStart),
        download: Math.round(nav.responseEnd - nav.responseStart),
        dom_interactive: Math.round(nav.domInteractive - nav.startTime),
        dom_complete: Math.round(nav.domComplete - nav.startTime),
        load_event: Math.round(nav.loadEventEnd - nav.startTime),
        transfer_size: nav.transferSize || 0,
        encoded_body_size: nav.encodedBodySize || 0,
        decoded_body_size: nav.decodedBodySize || 0,
        redirect_count: nav.redirectCount || 0,
        protocol: nav.nextHopProtocol || "",
      };
    }
  } catch (e) { /* not available */ }

  // Core Web Vitals from PerformanceObserver entries already buffered
  try {
    // Largest Contentful Paint
    const lcpEntries = performance.getEntriesByType("largest-contentful-paint");
    if (lcpEntries.length > 0) {
      const lcp = lcpEntries[lcpEntries.length - 1];
      result.metrics.lcp = Math.round(lcp.startTime);
      result.metrics.lcp_element = lcp.element ? lcp.element.tagName.toLowerCase() : null;
      result.metrics.lcp_url = lcp.url || null;
    }
  } catch (e) { /* LCP not available via getEntries on all browsers */ }

  // First Contentful Paint
  try {
    const paintEntries = performance.getEntriesByType("paint");
    for (const p of paintEntries) {
      if (p.name === "first-contentful-paint") {
        result.metrics.fcp = Math.round(p.startTime);
      }
      if (p.name === "first-paint") {
        result.metrics.fp = Math.round(p.startTime);
      }
    }
  } catch (e) { /* paint not available */ }

  // Cumulative Layout Shift (approximate from buffered entries)
  try {
    const clsEntries = performance.getEntriesByType("layout-shift");
    let clsValue = 0;
    let sessionValue = 0;
    let sessionEntries = [];
    let maxSessionValue = 0;
    for (const entry of clsEntries) {
      if (!entry.hadRecentInput) {
        if (sessionEntries.length > 0 &&
            entry.startTime - sessionEntries[sessionEntries.length - 1].startTime > 1000) {
          maxSessionValue = Math.max(maxSessionValue, sessionValue);
          sessionValue = 0;
          sessionEntries = [];
        }
        sessionValue += entry.value;
        sessionEntries.push(entry);
        clsValue += entry.value;
      }
    }
    maxSessionValue = Math.max(maxSessionValue, sessionValue);
    result.metrics.cls = Math.round(maxSessionValue * 1000) / 1000;
    result.metrics.cls_total = Math.round(clsValue * 1000) / 1000;
  } catch (e) { /* CLS not available */ }

  // Resource entries (scripts, styles, images, fonts)
  try {
    const resources = performance.getEntriesByType("resource");
    const byType = { script: [], stylesheet: [], img: [], font: [], other: [] };
    let totalTransfer = 0;
    let renderBlocking = 0;

    for (const r of resources) {
      totalTransfer += r.transferSize || 0;
      const type =
        r.initiatorType === "script" ? "script" :
        r.initiatorType === "link" || r.initiatorType === "css" ? "stylesheet" :
        r.initiatorType === "img" ? "img" :
        r.initiatorType === "font" || (r.name && /\.(woff2?|ttf|otf|eot)(\?|$)/i.test(r.name)) ? "font" :
        "other";
      byType[type].push({
        url: r.name.length > 200 ? r.name.slice(0, 200) : r.name,
        type: type,
        transfer_size: r.transferSize || 0,
        duration: Math.round(r.duration),
        render_blocking: r.renderBlockingStatus === "blocking",
      });
      if (r.renderBlockingStatus === "blocking") renderBlocking++;
    }

    result.resources = {
      total_count: resources.length,
      total_transfer_bytes: totalTransfer,
      render_blocking_count: renderBlocking,
      by_type: {
        scripts: { count: byType.script.length, total_bytes: byType.script.reduce((s, r) => s + r.transfer_size, 0) },
        stylesheets: { count: byType.stylesheet.length, total_bytes: byType.stylesheet.reduce((s, r) => s + r.transfer_size, 0) },
        images: { count: byType.img.length, total_bytes: byType.img.reduce((s, r) => s + r.transfer_size, 0) },
        fonts: { count: byType.font.length, total_bytes: byType.font.reduce((s, r) => s + r.transfer_size, 0) },
        other: { count: byType.other.length, total_bytes: byType.other.reduce((s, r) => s + r.transfer_size, 0) },
      },
      slowest: [...byType.script, ...byType.stylesheet, ...byType.img, ...byType.font, ...byType.other]
        .sort((a, b) => b.duration - a.duration)
        .slice(0, 10),
      largest: [...byType.script, ...byType.stylesheet, ...byType.img, ...byType.font, ...byType.other]
        .sort((a, b) => b.transfer_size - a.transfer_size)
        .slice(0, 10),
    };
  } catch (e) {
    result.resources = { total_count: 0, total_transfer_bytes: 0, render_blocking_count: 0, by_type: {}, slowest: [], largest: [] };
  }

  // DOM size metrics
  try {
    result.metrics.dom_elements = document.getElementsByTagName("*").length;
    result.metrics.dom_depth = (() => {
      let max = 0;
      const walk = (el, d) => { max = Math.max(max, d); for (const c of el.children) walk(c, d + 1); };
      walk(document.documentElement, 0);
      return max;
    })();
  } catch (e) { /* DOM metrics not available */ }

  // Image optimization checks
  try {
    const images = document.querySelectorAll("img");
    let lazyLoaded = 0;
    let missingDimensions = 0;
    let oversized = 0;
    // Only an image that starts far below the first screen gains from waiting, and only when it weighs something.
    let late = 0, lateBytes = 0;
    const weight = (src) => { const e = performance.getEntriesByName(src)[0]; return e ? e.encodedBodySize || e.transferSize || 0 : 0; };
    for (const img of images) {
      if (img.loading === "lazy") lazyLoaded++;
      else if (img.getBoundingClientRect().top + scrollY > innerHeight * 1.5) { late++; lateBytes += weight(img.currentSrc); }
      if (!img.width && !img.height && !img.style.width && !img.style.height) missingDimensions++;
      if (img.naturalWidth > 0 && img.clientWidth > 0 && img.naturalWidth > img.clientWidth * 2) oversized++;
    }
    result.metrics.images_total = images.length;
    result.metrics.images_lazy = lazyLoaded;
    result.metrics.images_late = late;
    result.metrics.images_late_bytes = lateBytes;
    result.metrics.images_missing_dimensions = missingDimensions;
    result.metrics.images_oversized = oversized;
  } catch (e) { /* image check not available */ }

  return result;
})()
