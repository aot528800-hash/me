(function () {
  'use strict';

  /* ---------------- 路由表 ---------------- */
  var ROUTES = ['/', '/story', '/football', '/blog', '/post', '/tips'];
  var TITLES = {
    '/': 'Chew Teck Wai',
    '/story': '时间线 — Chew Teck Wai',
    '/football': '后腰 — Chew Teck Wai',
    '/blog': '博客 — Chew Teck Wai',
    '/post': '博客 — Chew Teck Wai',
    '/tips': '班级小贴士 — Chew Teck Wai'
  };

  var views = Array.prototype.slice.call(document.querySelectorAll('.view'));
  var progress = document.getElementById('progress');
  var root = document.documentElement;

  /* 博客目录与推荐由构建脚本静态生成，不需要网络加载。
     旧的 #/blog/slug 地址保留为指向实体文章的跳转。 */
  var siteScript = document.currentScript;
  var SITE_ROOT = new URL('../', siteScript.src);
  var staticPost = root.getAttribute('data-default-slug');
  var originalTitle = document.title;
  var articleLinks = Object.create(null);
  document.querySelectorAll('.blog-row[data-slug]').forEach(function (link) {
    articleLinks[link.getAttribute('data-slug')] = new URL(link.getAttribute('data-permalink'), SITE_ROOT).href;
  });

  function parseHash(hash) {
    var h = String(hash || '').replace(/^#/, '').replace(/\/+$/, '');
    var base = staticPost ? '/post' : '/';
    if (!h) return { route: base };
    if (h === 'main') return { route: null, anchor: 'main' };
    var m = /^\/blog\/([A-Za-z0-9_-]+)$/.exec(h);
    if (m) return articleLinks[m[1]]
      ? { redirect: articleLinks[m[1]] }
      : { route: '/blog', missing: true };
    if (h === '/contact') return { route: '/', anchor: 'contact' };
    if (h.charAt(0) !== '/' && document.getElementById(h)) return { route: base, anchor: h };
    if (h === '/post' && !staticPost) return { route: '/blog', missing: true };
    return ROUTES.indexOf(h) > -1 ? { route: h } : { route: '/', missing: true };
  }

  /* ---------------- 阅读进度线（仅 /story） ---------------- */
  var rafId = 0;

  function paintProgress() {
    rafId = 0;
    if (!progress) return;
    var isStory = root.getAttribute('data-route') === '/story';
    var max = root.scrollHeight - window.innerHeight;
    var p = (isStory && max > 0) ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    progress.style.setProperty('--p', String(p));
  }

  function queueProgress() {
    if (!rafId) rafId = window.requestAnimationFrame(paintProgress);
  }

  window.addEventListener('scroll', queueProgress, { passive: true });
  window.addEventListener('resize', queueProgress);

  /* ---------------- 视图切换 ----------------
     C10：只在路由真的变化时滚回顶部；首次进入不动，保留浏览器原生滚动恢复。 */
  var prevKey = null;

  function markZoomable() {
    /* 给当前可见视图里的图片和 SVG 信息图补上「可点、可聚焦」的语义。
       只标语义，不绑事件——点击统一走下面的 document 委托，博客正文后渲染也覆盖得到。 */
    var nodes = document.querySelectorAll('.view img, .view svg.art-fig');
    Array.prototype.forEach.call(nodes, function (el) {
      if (el.closest('.lightbox')) return;
      // 键盘和鼠标用户都能放大图像（包括二维码）。
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
      if (!el.hasAttribute('aria-label')) {
        var label = el.getAttribute('alt') || el.getAttribute('aria-label') || '图片';
        el.setAttribute('aria-label', label + '，放大查看');
      }
    });
  }

  function syncNav(route) {
    document.querySelectorAll('.site-nav a').forEach(function (a) {
      var target = new URL(a.href).hash.replace(/^#/, '');
      if (target === (route === '/post' ? '/blog' : route)) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
  }

  function showMissing(route) {
    var toast = document.querySelector('.route-toast');
    if (toast) toast.remove();
    toast = document.createElement('div');
    toast.className = 'route-toast';
    toast.setAttribute('role', 'status');
    toast.textContent = route === '/blog' ? '没找到这篇文章，已返回全部文章。' : '这个地址不存在，已返回首页。';
    document.body.appendChild(toast);
    setTimeout(function () { toast.remove(); }, 6000);
  }

  function applyRoute() {
    var parsed = parseHash(window.location.hash);
    if (parsed.redirect) { window.location.replace(parsed.redirect); return; }
    var route = parsed.route || root.getAttribute('data-route') || '/';
    var changed = prevKey !== null && route !== prevKey;
    views.forEach(function (view) {
      view.classList.toggle('is-active', view.getAttribute('data-view') === route);
    });
    root.setAttribute('data-route', route);
    root.classList.add('js');
    document.title = route === '/post' && staticPost ? originalTitle : TITLES[route];
    syncNav(route);
    if (parsed.anchor) {
      var anchor = document.getElementById(parsed.anchor);
      if (anchor) anchor.scrollIntoView();
    } else if (changed) {
      window.scrollTo(0, 0);
      var heading = document.querySelector('.view.is-active h1');
      if (heading) { heading.setAttribute('tabindex', '-1'); heading.focus({preventScroll: true}); }
    }
    prevKey = route;
    queueProgress();
    markZoomable();
    if (parsed.missing) showMissing(route);
  }

  /* 保持正文跳转为焦点操作，不把 #main 交给路由。 */
  var skip = document.querySelector('.skip-link');
  if (skip) skip.addEventListener('click', function (e) {
    e.preventDefault();
    var main = document.getElementById('main');
    main.focus({preventScroll: true});
    main.scrollIntoView();
  });
  window.addEventListener('hashchange', applyRoute);
  applyRoute();

  /* 联系入口在当前页已经位于该地址时，hashchange 不会触发。 */
  document.querySelectorAll('[data-contact]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      if (a.href === window.location.href) { e.preventDefault(); applyRoute(); }
    });
  });

  /* 提示词和代码原样复制，不包含按钮文字；不支持剪贴板时允许手动选中。 */
  document.querySelectorAll('.post-body pre > code').forEach(function (code) {
    var wrap = document.createElement('div');
    wrap.className = 'code-actions';
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'code-copy';
    button.textContent = '复制';
    button.setAttribute('aria-label', '复制此代码或提示词');
    var status = document.createElement('span');
    status.setAttribute('role', 'status');
    wrap.appendChild(button);
    wrap.appendChild(status);
    code.parentNode.before(wrap);
    button.addEventListener('click', function () {
      function manual() {
        var range = document.createRange();
        range.selectNodeContents(code);
        var selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        status.textContent = '已选中文本，请手动复制';
      }
      if (!navigator.clipboard || !navigator.clipboard.writeText) { manual(); return; }
      navigator.clipboard.writeText(code.textContent).then(function () {
        status.textContent = '已复制';
      }, manual);
    });
  });

  /* 班级小贴士：一键复制请假模板。
     file:// 下 navigator.clipboard 常被禁，退回 execCommand；
     都不行就提示手动选中，不弹窗、不打断阅读。 */
  var tplBtn = document.getElementById('tpl-copy');
  var tplPre = document.getElementById('tpl-text');
  var tplStatus = document.getElementById('tpl-status');
  if (tplBtn && tplPre && tplStatus) {
    var tplTimer = null;
    function tplDone(ok) {
      tplStatus.textContent = ok ? '已复制' : '请手动选中复制';
      if (tplTimer) clearTimeout(tplTimer);
      tplTimer = setTimeout(function () { tplStatus.textContent = ''; }, 2600);
    }
    function tplFallback(text) {
      try {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.top = '-1000px';
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand('copy');
        document.body.removeChild(ta);
        tplDone(ok);
      } catch (e) { tplDone(false); }
    }
    tplBtn.addEventListener('click', function () {
      var text = tplPre.textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(
          function () { tplDone(true); },
          function () { tplFallback(text); }
        );
      } else {
        tplFallback(text);
      }
    });
  }

  /* 回到顶部：滚动过 1.2 屏才淡入（刚下滑一点不冒按钮）。
     scroll 用 rAF 合并，一次滚动只算一次；系统开了「减少动态效果」就直接跳，不做平滑。 */
  var toTop = document.getElementById('to-top');
  if (toTop) {
    var toTopRaf = 0;
    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    function syncToTop() {
      toTopRaf = 0;
      toTop.classList.toggle('is-visible', window.scrollY > window.innerHeight * 1.2);
    }
    function queueToTop() {
      if (!toTopRaf) toTopRaf = window.requestAnimationFrame(syncToTop);
    }

    window.addEventListener('scroll', queueToTop, { passive: true });
    window.addEventListener('resize', queueToTop, { passive: true });

    toTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduceMotion.matches ? 'auto' : 'smooth' });
      /* 回顶后按钮随即隐藏，焦点留在隐藏元素上会让读屏用户失去落点，交还给文档 */
      if (typeof toTop.blur === 'function') toTop.blur();
    });

    syncToTop();
  }

  /* ---------------- 图片放大（J-46） ----------------
     点任意图片：独立铺满窗口看；点图片循环 适应 → 1:1 → 2x → 3x → 回适应。
     关闭：点画面外、点右上角关闭、按 ESC。关闭后焦点回到原来那张图。
     事件委托：博客正文是脚本渲染的，绑 document 才能覆盖所有图片。
     博客里的内联 SVG 信息图（.art-fig）同样可点开。 */
  var lb = document.getElementById('lightbox');
  var lbStage = document.getElementById('lightbox-stage');
  var lbClose = document.getElementById('lightbox-close');
  var lbCap = document.getElementById('lightbox-cap');
  var lbReturn = null;
  var lbBase = 0;           // 打开时的基准宽度（照片取原像素，SVG 取适应宽度），缩放都按它算
  var lbSteps = [1, 2, 3];
  var lbStep = -1;          // -1 = 适应窗口

  function lbFit() {
    lbStep = -1;
    lb.classList.remove('is-raw');
    var m = lbStage.firstElementChild;
    if (m) { m.style.width = ''; m.style.maxWidth = '100%'; m.style.maxHeight = '100%'; }
  }

  function lbZoom(step) {
    var m = lbStage.firstElementChild;
    if (!m) return;
    lbStep = step;
    lb.classList.add('is-raw');
    m.style.maxWidth = 'none';
    m.style.maxHeight = 'none';
    m.style.width = Math.round(lbBase * lbSteps[step]) + 'px';
    if (m.tagName && m.tagName.toLowerCase() === 'svg') m.style.height = 'auto';
  }

  if (lb && lbStage) {
    // 灯箱打开时让背景整体 inert：既挡 Tab，也挡读屏读到弹层后面的内容
    var bgNodes = document.querySelectorAll('.site-header, main, .site-footer, .to-top');
    function setBackgroundInert(on) {
      Array.prototype.forEach.call(bgNodes, function (node) {
        if (on) node.setAttribute('inert', '');
        else node.removeAttribute('inert');
      });
    }

    function lbOpen(el) {
      var isSvg = el.tagName && el.tagName.toLowerCase() === 'svg';
      lbReturn = el;
      lbStage.textContent = '';
      var big;
      if (isSvg) {
        big = el.cloneNode(true);
        big.setAttribute('class', 'lightbox-media lightbox-media--svg');
        big.removeAttribute('style');
        lbCap.textContent = el.getAttribute('aria-label') || '';
      } else {
        var src = el.currentSrc || el.getAttribute('src');
        if (!src) return;
        big = document.createElement('img');
        big.className = 'lightbox-media';
        big.src = src;
        big.alt = el.getAttribute('alt') || '';
        big.decoding = 'async';
        lbCap.textContent = el.getAttribute('alt') || '';
      }
      lbStage.appendChild(big);
      lb.hidden = false;
      setBackgroundInert(true);
      root.classList.add('lb-locked');
      /* 打开时锁住背景滚动，关回去再放行；手机上避免穿透滑动 */
      document.body.style.overflow = 'hidden';
      lbFit();
      /* 基准宽度优先级：原图已解码就用 naturalWidth；懒加载还没解码时退到标签上的
         width 属性（本站每张图都写了原尺寸），最后才量当前渲染宽。 */
      lbBase = isSvg
        ? (Math.round(big.getBoundingClientRect().width) || 800)
        : (el.naturalWidth || parseInt(el.getAttribute('width'), 10) ||
           Math.round(big.getBoundingClientRect().width) || 800);
      if (!isSvg && !el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
      if (lbClose) lbClose.focus();
    }

    function lbShut() {
      if (lb.hidden) return;
      lb.hidden = true;
      setBackgroundInert(false);
      lb.classList.remove('is-raw');
      lbStage.textContent = '';
      root.classList.remove('lb-locked');
      document.body.style.overflow = '';
      if (lbReturn && typeof lbReturn.focus === 'function') lbReturn.focus();
      lbReturn = null;
    }

    /* 点击：图片本体开灯箱；灯箱内点图切换缩放档；点空白关闭 */
    document.addEventListener('click', function (e) {
      var t = e.target;
      if (!t || t.nodeType !== 1) return;
      if (lb.contains(t)) {
        if (t === lbClose) { lbShut(); return; }
        /* 点图片本体（含 SVG 内部的 path/rect）都算：往上找最近的媒体元素 */
        var hit = t.classList && t.classList.contains('lightbox-media') ? t : (t.closest ? t.closest('.lightbox-media') : null);
        if (hit) {
          if (lbStep + 1 >= lbSteps.length) { lbFit(); }
          else { lbZoom(lbStep + 1); }
          return;
        }
        if (t === lbStage || t === lb) { lbShut(); }
        return;
      }
      if (t.tagName === 'IMG') {
        e.preventDefault();
        lbOpen(t);
        return;
      }
      var fig = t.closest ? t.closest('svg.art-fig') : null;
      if (fig) {
        e.preventDefault();
        lbOpen(fig);
      }
    });

    /* 键盘也能开图：焦点在图片或信息图上，回车/空格即可 */
    document.addEventListener('keydown', function (e) {
      if (!lb.hidden) {
        // 弹层内只有关闭按钮可聚焦，Tab 一律留在按钮上，配合 inert 形成完整焦点陷阱
        if (e.key === 'Tab') { e.preventDefault(); if (lbClose) lbClose.focus(); return; }
        if (e.key === 'Escape' || e.key === 'Esc') { e.preventDefault(); lbShut(); }
        return;
      }
      var t = e.target;
      if (!t || (e.key !== 'Enter' && e.key !== ' ')) return;
      if (t.tagName === 'IMG') {
        e.preventDefault();
        lbOpen(t);
        return;
      }
      var fig = t.closest ? t.closest('svg.art-fig') : null;
      if (fig) { e.preventDefault(); lbOpen(fig); }
    });

    /* 灯箱里图片自己抛错时（本地 file:// 也能触发），保持关闭态即可，不弹提示 */
    lbStage.addEventListener('error', function () { lbShut(); }, true);
  }
})();
