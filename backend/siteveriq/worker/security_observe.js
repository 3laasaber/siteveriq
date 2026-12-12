// Collect security-relevant facts from the current page for security_checks.py.
// Reports what the browser observed; it decides nothing.
async () => {
  const forms = [];
  for (const form of document.querySelectorAll("form")) {
    const fields = [];
    for (const el of form.querySelectorAll("input, select, textarea")) {
      fields.push({
        name: el.name || el.id || "",
        type: (el.type || "text").toLowerCase(),
        autocomplete: el.getAttribute("autocomplete") || "",
      });
    }
    // Check for CSRF token: hidden input with 'csrf' or 'token' in name, or meta tag
    const hasCsrf =
      !!form.querySelector('input[type="hidden"][name*="csrf" i]') ||
      !!form.querySelector('input[type="hidden"][name*="token" i]') ||
      !!form.querySelector('input[type="hidden"][name*="_token" i]') ||
      !!document.querySelector('meta[name*="csrf" i]');

    forms.push({
      action: form.action || "",
      method: (form.method || "get").toLowerCase(),
      fields,
      has_csrf: hasCsrf,
    });
  }

  // Collect external resources loaded by the page
  const resources = [];
  const seen = new Set();
  for (const entry of performance.getEntriesByType("resource")) {
    if (!seen.has(entry.name)) {
      seen.add(entry.name);
      let type = "other";
      if (entry.initiatorType === "script" || entry.name.endsWith(".js")) type = "script";
      else if (entry.initiatorType === "css" || entry.name.endsWith(".css")) type = "stylesheet";
      else if (entry.initiatorType === "img") type = "image";
      else if (entry.initiatorType === "iframe") type = "iframe";
      else if (entry.initiatorType === "xmlhttprequest" || entry.initiatorType === "fetch") type = "xhr";
      else if (entry.initiatorType === "link") type = "link";
      resources.push({ url: entry.name, type });
    }
  }

  // Check for inline event handlers (potential XSS vectors)
  let inlineHandlers = 0;
  const eventAttrs = [
    "onclick", "onload", "onerror", "onmouseover", "onfocus",
    "onblur", "onsubmit", "onchange", "onkeyup", "onkeydown",
  ];
  for (const el of document.querySelectorAll("*")) {
    for (const attr of eventAttrs) {
      if (el.hasAttribute(attr)) inlineHandlers++;
    }
    if (inlineHandlers > 50) break; // enough to report
  }

  // Check for javascript: URLs
  const jsLinks = [];
  for (const a of document.querySelectorAll("a[href]")) {
    if (a.href.startsWith("javascript:") && a.href !== "javascript:void(0)") {
      jsLinks.push(a.href.slice(0, 100));
      if (jsLinks.length >= 10) break;
    }
  }

  // Check meta tags for security relevance
  const metaTags = {};
  for (const meta of document.querySelectorAll("meta")) {
    const name = (meta.getAttribute("name") || meta.getAttribute("http-equiv") || "").toLowerCase();
    if (name) metaTags[name] = meta.getAttribute("content") || "";
  }

  return {
    forms,
    resources,
    inline_handlers: inlineHandlers,
    javascript_links: jsLinks,
    meta_tags: metaTags,
    page_url: location.href,
    is_https: location.protocol === "https:",
  };
};
