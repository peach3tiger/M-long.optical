/* Shop video (offers pages, EN and VI): one script for both languages.
   Two conditions before any request to YouTube: (1) the visitor has accepted the CookieYes
   "functional" category, (2) the visitor presses Play. Consent is only read (getCkyConsent and the
   cookieyes_consent_update event, both documented by CookieYes), never written here. Preferences
   reopen through the documented "cky-banner-element" class on the notice button. Without CookieYes
   on the page the answer is always "no". Withdrawing consent removes the iframe and brings the
   photo back. Language-specific text lives in the page markup (aria-label, notice, data-video-title).
   Embedded third-party media = CookieYes "Functional" ("other third-party features"). If a later scan
   files YouTube cookies under another category, CookieYes' own iframe blocking still holds the video
   back until that category is accepted. */
(function () {
  var VIDEO_CATEGORY = 'functional';
  var sec = document.querySelector('.shopvideo');
  if (!sec) return;
  var frame = sec.querySelector('.shopvideo__frame');
  var btn = sec.querySelector('.shopvideo__play');
  var note = sec.querySelector('.shopvideo__notice');
  if (!frame || !btn || !note) return;
  function hasConsent() {
    try {
      if (typeof window.getCkyConsent === 'function') {
        var c = window.getCkyConsent();
        return !!(c && c.categories && c.categories[VIDEO_CATEGORY] === true);
      }
    } catch (e) {}
    return false;
  }
  function load() {
    var f = document.createElement('iframe');
    /* autoplay=1 starts the video on the visitor's own press of Play, never on page load */
    f.src = 'https://www.youtube-nocookie.com/embed/' + btn.getAttribute('data-video') + '?rel=0&playsinline=1&autoplay=1';
    f.title = sec.getAttribute('data-video-title') || '';
    f.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    f.referrerPolicy = 'strict-origin-when-cross-origin';
    f.allowFullscreen = true;
    note.hidden = true; btn.hidden = true; frame.appendChild(f); f.focus();
  }
  function unload() {
    var f = frame.querySelector('iframe');
    if (f) frame.removeChild(f);
    btn.hidden = false;
  }
  btn.addEventListener('click', function () { if (hasConsent()) load(); else note.hidden = false; });
  document.addEventListener('cookieyes_consent_update', function () { if (!hasConsent()) unload(); else note.hidden = true; });
})();
