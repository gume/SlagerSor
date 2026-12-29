/* Tooltips for the console buttons: a short description appears in a bubble
   after the pointer rests on a button (about 450 ms). The text comes from
   data-tip / data-tip-i18n (translated with window.__slT) or from the static
   table in fetch-helpers.js (tipText). Includes the buttons of the song
   dialog, which is re-rendered often. */
(() => {
  'use strict';

  const DELAY_MS = 450;
  const OFFSET = 10;
  const MAX_LEFT = 8;
  let timer = 0;
  let bubble = null;
  let target = null;

  function text(el) {
    if (!el) return '';
    if (el.dataset.tip) return el.dataset.tip;
    if (el.dataset.tipI18n) {
      const translate = window.__slT;
      if (typeof translate === 'function') return translate(el.dataset.tipI18n);
    }
    const id = el.id || '';
    if (window.SlS && typeof window.SlS.tipText === 'function') {
      return window.SlS.tipText(id);
    }
    return '';
  }

  function ensureBubble() {
    if (bubble && bubble.isConnected) return bubble;
    bubble = document.createElement('div');
    bubble.className = 'hint-bubble';
    bubble.setAttribute('role', 'tooltip');
    bubble.hidden = true;
    document.body.appendChild(bubble);
    return bubble;
  }

  function place(el) {
    const box = ensureBubble();
    const rect = el.getBoundingClientRect();
    box.hidden = false;
    box.style.left = '0px';
    box.style.top = '0px';
    const width = box.offsetWidth;
    const height = box.offsetHeight;
    let left = rect.left + rect.width / 2 - width / 2;
    left = Math.max(MAX_LEFT, Math.min(left, window.innerWidth - width - MAX_LEFT));
    let top = rect.top - height - OFFSET;
    if (top < 4) top = rect.bottom + OFFSET;
    box.style.left = `${Math.round(left)}px`;
    box.style.top = `${Math.round(top)}px`;
    // Point the arrow at the control (or place it above when shown below).
    box.classList.toggle('below', top > rect.top);
  }

  function show(el) {
    const message = text(el);
    if (!message) return;
    target = el;
    const box = ensureBubble();
    box.textContent = message;
    place(el);
  }

  function hide() {
    window.clearTimeout(timer);
    timer = 0;
    target = null;
    if (bubble) bubble.hidden = true;
  }

  function candidate(node) {
    if (!node || !node.closest) return null;
    const el = node.closest('button, .btn, [data-tip-i18n], [data-tip]');
    if (!el || el.closest('.hint-bubble')) return null;
    return el;
  }

  function onPointerOver(event) {
      if (event.pointerType === 'touch') return;
      const el = candidate(event.target);
      if (!el || el === target) return;
      hide();
      if (!text(el)) return;
      timer = window.setTimeout(() => show(el), DELAY_MS);
  }

  // mouseover covers browsers/environments without Pointer Events.
  document.addEventListener('pointerover', onPointerOver, true);
  document.addEventListener('mouseover', onPointerOver, true);

  document.addEventListener(
    'pointerout',
    (event) => {
      const el = candidate(event.target);
      if (!el) return;
      if (el.contains(event.relatedTarget)) return;
      hide();
    },
    true,
  );

  // Keyboard users get the same bubble on focus (tabbing through the form).
  document.addEventListener('focusin', (event) => {
    const el = candidate(event.target);
    if (el) show(el);
  });
  document.addEventListener('focusout', hide);
  document.addEventListener(
    'click',
    () => {
      // A click may place the caret in a field while the bubble is up.
      if (bubble && !bubble.hidden) hide();
    },
    true,
  );
  window.addEventListener('scroll', hide, { passive: true });
  window.addEventListener('resize', hide);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') hide();
  });
})();
